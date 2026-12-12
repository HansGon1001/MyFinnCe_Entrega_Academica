"""Selección explícita de PostgreSQL para los perfiles locales."""

from os import environ

from config.database_guard import AUTHORIZED_TARGETS, DatabaseGuardError, Operation
from config.database_tools import migration_operation, refuse_database_lifecycle


def local_databases(environment, disabled_databases):
    enabled = environ.get("MYFINNCE_ENABLE_POSTGRESQL", "0")
    operation = migration_operation.get()
    if "MYFINNCE_MIGRATION_TARGET" in environ:
        if operation is None or environ["MYFINNCE_MIGRATION_TARGET"] != environment or enabled != "1":
            refuse_database_lifecycle()
    elif operation is not None:
        refuse_database_lifecycle()

    if enabled == "0":
        return disabled_databases
    if enabled != "1":
        raise DatabaseGuardError("MYFINNCE_ENABLE_POSTGRESQL debe ser 0 o 1.")

    destination, = (
        entry.destination for entry in AUTHORIZED_TARGETS
        if entry.destination.environment == environment and (operation or Operation.DML) in entry.operations
    )
    config = {
        "ENGINE": "config.postgresql",
        "HOST": destination.host,
        "PORT": destination.port,
        "NAME": destination.database,
        "USER": destination.role,
    }
    if environment == "test":
        config["TEST"] = {"NAME": destination.database}
    return {destination.alias: config}
