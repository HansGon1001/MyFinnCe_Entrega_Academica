"""Validación de destino e identidad antes de entregar una conexión PostgreSQL."""

import re
from collections.abc import Callable, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from enum import Enum
from ipaddress import ip_address
from os import environ

from django.core.exceptions import ImproperlyConfigured


class DatabaseGuardError(ImproperlyConfigured):
    """La operación no puede continuar con las garantías requeridas."""


class Operation(Enum):
    READ = "read"
    DML = "dml"
    DDL = "ddl"
    INSPECT_MIGRATIONS = "inspect_migrations"
    PROVISION_DEMO_USERS = "provision_demo_users"
    RUN_TESTS = "run_tests"
    RESET_TEST = "reset_test"
    CREATE_DATABASE = "create_database"
    DROP_DATABASE = "drop_database"


@dataclass(frozen=True)
class Destination:
    environment: str
    alias: str
    host: str
    port: int
    database: str
    schema: str
    role: str


@dataclass(frozen=True)
class Authorization:
    destination: Destination
    operations: frozenset[Operation]
    server_id: str
    marker: str


@dataclass(frozen=True)
class ServerIdentity:
    server_id: str
    port: int
    database: str
    schema: str
    role: str
    session_role: str
    search_path: tuple[str, ...]
    marker: str


ENVIRONMENTS = frozenset({"development", "test", "azure"})
SHARED_LOCAL_ENDPOINT = ("127.0.0.1", 5432)
MIGRATION_ROLES = {"development": "dev_migrate", "test": "test_migrate"}
SHARED_LOCAL_DESTINATIONS = {
    "development": ("myfinnce_dev", frozenset({"dev_app", "dev_migrate"})),
    "test": ("myfinnce_test", frozenset({"test_app", "test_migrate"})),
}
AUTHORIZED_TARGETS = tuple(
    Authorization(
        Destination(environment, "default", *SHARED_LOCAL_ENDPOINT, database, "myfinnce_app", role),
        operations, "2222222222222222222", marker,
    )
    for environment, database, marker, role, operations in (
        ("development", "myfinnce_dev", "myfinnce-dev-ac02", "dev_app", frozenset({Operation.READ, Operation.DML})),
        ("test", "myfinnce_test", "myfinnce-test-ac02", "test_app", frozenset({Operation.READ, Operation.DML, Operation.RUN_TESTS})),
        ("development", "myfinnce_dev", "myfinnce-dev-ac02", MIGRATION_ROLES["development"], frozenset({Operation.INSPECT_MIGRATIONS, Operation.DDL, Operation.PROVISION_DEMO_USERS})),
        ("test", "myfinnce_test", "myfinnce-test-ac02", MIGRATION_ROLES["test"], frozenset({Operation.INSPECT_MIGRATIONS, Operation.DDL, Operation.PROVISION_DEMO_USERS})),
    )
)
TEST_OPERATIONS = frozenset({Operation.RUN_TESTS, Operation.RESET_TEST})
PROVISIONING_OPERATIONS = frozenset({Operation.CREATE_DATABASE, Operation.DROP_DATABASE})
DATABASE_KEYS = frozenset({
    "ENGINE", "NAME", "HOST", "PORT", "USER", "PASSWORD", "OPTIONS", "TEST",
    "ATOMIC_REQUESTS", "AUTOCOMMIT", "CONN_MAX_AGE", "CONN_HEALTH_CHECKS", "TIME_ZONE",
})
TEST_KEYS = frozenset({"NAME", "MIRROR", "CHARSET", "COLLATION", "MIGRATE"})
IDENTIFIER = re.compile(r"[a-z_][a-z0-9_]{0,62}")
DNS_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")


def _explicit_host(host):
    if not isinstance(host, str) or len(host) > 253 or "%" in host:
        return False
    try:
        address = ip_address(host)
    except ValueError:
        labels = host.split(".")
        return (
            len(labels) > 1
            and bool(labels[-1])
            and "a" <= labels[-1][0] <= "z"
            and all(DNS_LABEL.fullmatch(label) for label in labels)
        )
    return str(address) == host and not address.is_unspecified


def _explicit_port(port):
    if isinstance(port, str) and re.fullmatch(r"[1-9][0-9]{0,4}", port):
        port = int(port)
    if type(port) is not int or not 1 <= port <= 65535:
        raise DatabaseGuardError("Se requiere un puerto PostgreSQL explícito y válido.")
    return port


def _reject_connection_overrides():
    if any(
        name.upper().startswith("PG")
        or name.upper() == "DATABASE_URL"
        or name.upper().endswith("_DATABASE_URL")
        for name in environ
    ):
        raise DatabaseGuardError("El proceso contiene variables de conexión no admitidas.")


def _requested_destination(environment, alias, databases, schema):
    if alias != "default" or not isinstance(databases, Mapping) or set(databases) != {alias}:
        raise DatabaseGuardError("Se requiere exclusivamente el alias default explícito.")
    config = databases[alias]
    if not isinstance(config, Mapping) or config.keys() - DATABASE_KEYS:
        raise DatabaseGuardError("La configuración contiene parámetros no admitidos.")
    if config.get("ENGINE") not in ("django.db.backends.postgresql", "config.postgresql"):
        raise DatabaseGuardError("Se requiere una configuración estructurada de PostgreSQL.")
    if config.get("OPTIONS", {}) != {} or config.get("PASSWORD", "") != "":
        raise DatabaseGuardError("Las opciones y credenciales de conexión requieren un adaptador aprobado.")

    database, role, host = (config.get(key) for key in ("NAME", "USER", "HOST"))
    if not all(
        isinstance(value, str) and IDENTIFIER.fullmatch(value)
        for value in (database, schema, role)
    ):
        raise DatabaseGuardError("Se requieren nombres explícitos de base, esquema y rol.")
    if database == "myfinnce_db" or schema == "myfinnce":
        raise DatabaseGuardError("El destino histórico está prohibido.")
    if not _explicit_host(host):
        raise DatabaseGuardError("Se requiere un único host explícito.")

    test_config = config.get("TEST", {})
    if (
        not isinstance(test_config, Mapping)
        or test_config.keys() - TEST_KEYS
        or any(test_config.get(key) is not None for key in ("MIRROR", "CHARSET", "COLLATION"))
        or test_config.get("MIGRATE", True) is not True
    ):
        raise DatabaseGuardError("Las opciones alternativas de TEST están prohibidas.")
    expected_test_name = database if environment == "test" else None
    if test_config.get("NAME") != expected_test_name:
        raise DatabaseGuardError("TEST.NAME solo se admite en TEST y debe coincidir con su base precreada.")

    return Destination(environment, alias, host, _explicit_port(config.get("PORT")), database, schema, role)


def _is_shared_local_destination(destination):
    local_target = SHARED_LOCAL_DESTINATIONS.get(destination.environment)
    if local_target is None or (destination.host, destination.port) != SHARED_LOCAL_ENDPOINT:
        return False
    database, roles = local_target
    return destination.database == database and destination.role in roles


def _can_share_server(authorization, other):
    return (
        _is_shared_local_destination(authorization.destination)
        and _is_shared_local_destination(other.destination)
        and authorization.server_id == other.server_id
        and isinstance(other.marker, str)
        and bool(other.marker.strip())
        and authorization.marker.strip() != other.marker.strip()
    )


def _authorize(environment, alias, databases, schema, operation, policy):
    if not isinstance(environment, str) or environment not in ENVIRONMENTS:
        raise DatabaseGuardError("Se requiere un entorno explícito y reconocido.")
    if not isinstance(operation, Operation) or operation in PROVISIONING_OPERATIONS:
        raise DatabaseGuardError("La operación requiere un aprovisionador autorizado por separado.")
    if operation in TEST_OPERATIONS and environment != "test":
        raise DatabaseGuardError("La operación está limitada a TEST.")

    _reject_connection_overrides()
    destination = _requested_destination(environment, alias, databases, schema)
    endpoint = (destination.host, destination.port)
    if endpoint == SHARED_LOCAL_ENDPOINT and not _is_shared_local_destination(destination):
        raise DatabaseGuardError("El servidor local admite únicamente las bases y roles DEV y TEST aprobados.")
    matches = [
        entry for entry in policy
        if entry.destination == destination and operation in entry.operations
    ]
    if len(matches) != 1:
        raise DatabaseGuardError("El destino y la operación requieren una autorización inequívoca.")
    authorization = matches[0]
    if not all(
        isinstance(value, str) and value.strip()
        for value in (authorization.server_id, authorization.marker)
    ):
        raise DatabaseGuardError("La política debe identificar el servidor y el marcador esperados.")
    if any(
        entry.destination.environment != environment and (
            entry.server_id == authorization.server_id
            or (entry.destination.host, entry.destination.port) == endpoint
        )
        and not _can_share_server(authorization, entry)
        for entry in policy
    ):
        raise DatabaseGuardError("La política comparte un servidor entre entornos.")
    return authorization


def open_verified_connection(
    *, environment, alias, databases, schema, operation, connector: Callable,
    read_identity: Callable, policy: tuple[Authorization, ...],
):
    """Transfiere la conexión verificada al llamador, que asume el cierre."""
    authorization = _authorize(environment, alias, databases, schema, operation, policy)
    destination = authorization.destination
    expected = ServerIdentity(
        server_id=authorization.server_id,
        port=destination.port,
        database=destination.database,
        schema=destination.schema,
        role=destination.role,
        session_role=destination.role,
        search_path=(destination.schema,),
        marker=authorization.marker,
    )
    try:
        connection = connector(destination)
    except DatabaseGuardError:
        raise
    except Exception:
        raise DatabaseGuardError("No se pudo abrir la conexión autorizada.") from None

    try:
        try:
            identity = read_identity(connection, destination)
        except Exception:
            raise DatabaseGuardError("No se pudo verificar la identidad del destino.") from None
        if type(identity) is not ServerIdentity or identity != expected:
            raise DatabaseGuardError("La identidad o el marcador no coinciden con la autorización.")
    except BaseException:
        _close_connection(connection)
        raise
    return connection


def _close_connection(connection):
    try:
        connection.close()
    except Exception:
        raise DatabaseGuardError("No se pudo cerrar la conexión verificada por la guarda.") from None


@contextmanager
def guarded_connection(
    *, environment, alias, databases, schema, operation, connector: Callable,
    policy: tuple[Authorization, ...] = (),
):
    connection = open_verified_connection(
        environment=environment, alias=alias, databases=databases, schema=schema,
        operation=operation, connector=connector, policy=policy,
        read_identity=lambda connection, destination: connection.read_identity(),
    )
    try:
        yield connection
    finally:
        _close_connection(connection)
