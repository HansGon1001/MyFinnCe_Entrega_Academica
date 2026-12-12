"""Backend Django que comprueba cada conexión física antes de usarla."""

from os import environ

from django.conf import settings
from django.db.backends.postgresql.base import DatabaseWrapper as PostgreSQLWrapper
from django.db.backends.postgresql.creation import DatabaseCreation
from django.db.backends.postgresql.operations import DatabaseOperations
from django.db.backends.postgresql.psycopg_any import IsolationLevel
from django.utils.asyncio import async_unsafe

from config.database_guard import (
    AUTHORIZED_TARGETS, DatabaseGuardError, Operation, ServerIdentity, open_verified_connection,
)
from config.database_tools import migration_operation, refuse_database_lifecycle


IDENTITY_SQL = """
    SELECT pg_catalog.host(pg_catalog.inet_server_addr()),
           control.system_identifier::pg_catalog.text, pg_catalog.inet_server_port(),
           pg_catalog.current_database(), pg_catalog.current_schema(),
           current_user, session_user, pg_catalog.current_schemas(false)::pg_catalog.text[],
           marker.marker
    FROM pg_catalog.pg_control_system() AS control
    CROSS JOIN myfinnce_guard.environment_marker AS marker
    WHERE marker.singleton
"""


def read_identity(connection, destination):
    with connection.cursor() as cursor:
        cursor.execute(IDENTITY_SQL)
        row = cursor.fetchone()
        if row is None or cursor.fetchone() is not None:
            raise DatabaseGuardError("Se requiere exactamente un marcador de entorno.")

    address, server_id, port, database, schema, role, session_role, search_path, marker = row
    if address != destination.host:
        raise DatabaseGuardError("La dirección del servidor no coincide con el destino.")
    return ServerIdentity(server_id, port, database, schema, role, session_role, tuple(search_path), marker)


class GuardedDatabaseCreation(DatabaseCreation):
    def create_test_db(self, *args, **kwargs):
        refuse_database_lifecycle()

    clone_test_db = destroy_test_db = create_test_db


class GuardedDatabaseOperations(DatabaseOperations):
    def sql_flush(self, *args, **kwargs):
        refuse_database_lifecycle()

    execute_sql_flush = sql_flush


class DatabaseWrapper(PostgreSQLWrapper):
    creation_class = GuardedDatabaseCreation
    ops_class = GuardedDatabaseOperations
    _migration_connection = None

    def get_connection_params(self):
        # Django llama a este método antes de get_new_connection. La guarda va primero.
        return {}

    @async_unsafe
    def get_new_connection(self, conn_params):
        operation = migration_operation.get()
        connection = self._open(operation or Operation.DML)
        if operation is not None:
            self._migration_connection = connection
        return connection

    def _open(self, operation):
        if settings.MYFINNCE_ENVIRONMENT == "azure":
            from config.azure_database import AZURE_POLICY, azure_databases, read_azure_identity

            if (
                environ.get("MYFINNCE_ENABLE_AZURE") != "1"
                or settings.SETTINGS_MODULE != "config.settings.azure"
            ):
                refuse_database_lifecycle()
            azure_databases({})  # Validate activation and migration context.
            return open_verified_connection(
                environment="azure", alias=self.alias,
                databases={**settings.DATABASES, self.alias: self.settings_dict},
                schema="myfinnce_app", operation=operation,
                policy=AUTHORIZED_TARGETS + AZURE_POLICY,
                connector=self._connect_approved, read_identity=read_azure_identity,
            )
        if environ.get("MYFINNCE_ENABLE_POSTGRESQL") != "1":
            raise DatabaseGuardError("PostgreSQL requiere habilitación local explícita.")
        if operation in (Operation.DDL, Operation.INSPECT_MIGRATIONS, Operation.PROVISION_DEMO_USERS):
            if environ.get("MYFINNCE_MIGRATION_TARGET") != settings.MYFINNCE_ENVIRONMENT:
                refuse_database_lifecycle()
        return open_verified_connection(
            environment=settings.MYFINNCE_ENVIRONMENT,
            alias=self.alias,
            databases={**settings.DATABASES, self.alias: self.settings_dict},
            schema="myfinnce_app",
            operation=operation,
            policy=AUTHORIZED_TARGETS,
            connector=self._connect_approved,
            read_identity=read_identity,
        )

    def _connect_approved(self, destination):
        password = environ.get(f"MYFINNCE_{destination.role.upper()}_PASSWORD")
        if not password:
            raise DatabaseGuardError("Falta la credencial del rol autorizado.")

        params = super().get_connection_params()
        self.isolation_level = IsolationLevel.READ_COMMITTED
        if destination.environment == "azure":
            from config.azure_database import azure_tls_options
            transport = azure_tls_options()
        else:
            transport = {"hostaddr": destination.host}
        return self.Database.connect(
            host=destination.host, port=destination.port, **transport,
            dbname=destination.database, user=destination.role, password=password,
            require_auth="scram-sha-256", connect_timeout=5, autocommit=True,
            client_encoding=params["client_encoding"], cursor_factory=params["cursor_factory"],
            context=params["context"], prepare_threshold=params["prepare_threshold"],
        )

    def verify_test_database(self):
        self._open(Operation.RUN_TESTS).close()

    def _nodb_cursor(self):
        refuse_database_lifecycle()

    def schema_editor(self, *, collect_sql=False, atomic=True):
        operation = migration_operation.get()
        if operation is not Operation.DDL and (
            operation is not Operation.INSPECT_MIGRATIONS or not collect_sql
        ):
            refuse_database_lifecycle()
        self.ensure_connection()
        if self.connection is None or self.connection is not self._migration_connection:
            refuse_database_lifecycle()
        return super().schema_editor(collect_sql=collect_sql, atomic=atomic)
