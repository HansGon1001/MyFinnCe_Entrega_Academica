"""Explicit academic Azure destination; never enables local persistence."""

from os import environ
from pathlib import Path

from config.database_guard import (
    Authorization, DatabaseGuardError, Destination, Operation, ServerIdentity,
)

AZURE_HOST = "example.postgres.database.azure.com"
AZURE_DATABASE = "myfinnce_azure"
AZURE_SERVER_ID = "1111111111111111111"
AZURE_MARKER = "myfinnce-azure-mf08"
AZURE_POLICY = tuple(
    Authorization(
        Destination("azure", "default", AZURE_HOST, 5432, AZURE_DATABASE,
                    "myfinnce_app", role),
        operations, AZURE_SERVER_ID, AZURE_MARKER,
    )
    for role, operations in (
        ("azure_app", frozenset({Operation.READ, Operation.DML})),
        ("azure_migrate", frozenset({Operation.DDL, Operation.INSPECT_MIGRATIONS})),
    )
)


def azure_databases(disabled_databases):
    from config.database_tools import migration_operation, refuse_database_lifecycle

    enabled = environ.get("MYFINNCE_ENABLE_AZURE", "0")
    target = environ.get("MYFINNCE_MIGRATION_TARGET")
    operation = migration_operation.get()
    if target is not None or operation is not None:
        if target != "azure" or operation not in (
            Operation.DDL, Operation.INSPECT_MIGRATIONS
        ) or enabled != "1":
            refuse_database_lifecycle()
    if enabled == "0":
        return disabled_databases
    if enabled != "1" or environ.get("MYFINNCE_ENABLE_POSTGRESQL", "0") != "0":
        raise DatabaseGuardError("Azure requires explicit, separate activation.")
    destination, = (
        entry.destination for entry in AZURE_POLICY
        if (operation or Operation.DML) in entry.operations
    )
    return {"default": {
        "ENGINE": "config.postgresql", "HOST": destination.host,
        "PORT": destination.port, "NAME": destination.database,
        "USER": destination.role,
    }}


def azure_tls_options():
    if environ.get("MYFINNCE_HOSTED") == "1":
        path = Path(__file__).resolve().parents[1] / "certificates" / "azure-postgresql-ca.pem"
    else:
        path = Path(environ.get("MYFINNCE_AZURE_CA_FILE", ""))
    if not path.is_absolute() or not path.is_file():
        raise DatabaseGuardError("Azure requires an explicit trusted CA file.")
    return {
        "sslmode": "verify-full", "sslrootcert": str(path),
        "gssencmode": "disable", "ssl_min_protocol_version": "TLSv1.2",
    }


AZURE_IDENTITY_SQL = """
    SELECT myfinnce_guard.server_identity(), pg_catalog.inet_server_port(),
           pg_catalog.current_database(), pg_catalog.current_schema(),
           current_user, session_user, pg_catalog.current_schemas(false)::pg_catalog.text[],
           marker.marker,
           EXISTS (SELECT 1 FROM pg_catalog.pg_stat_ssl
                   WHERE pid = pg_catalog.pg_backend_pid() AND ssl)
    FROM myfinnce_guard.environment_marker AS marker
    WHERE marker.singleton
"""


def read_azure_identity(connection, destination):
    with connection.cursor() as cursor:
        cursor.execute(AZURE_IDENTITY_SQL)
        row = cursor.fetchone()
        if row is None or cursor.fetchone() is not None:
            raise DatabaseGuardError("Azure requires exactly one environment marker.")
    server_id, port, database, schema, role, session_role, search_path, marker, tls = row
    if tls is not True:
        raise DatabaseGuardError("Azure requires a verified TLS connection.")
    return ServerIdentity(server_id, port, database, schema, role, session_role,
                          tuple(search_path), marker)
