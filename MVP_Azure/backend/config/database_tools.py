"""Controles del ciclo de vida administrativo y de pruebas."""

from collections.abc import Mapping
from contextvars import ContextVar
from os import environ

from django.conf import settings
from django.db import connections
from django.test import TestCase
from django.test.runner import DiscoverRunner
from django.test.utils import iter_test_cases

from .database_guard import DatabaseGuardError, MIGRATION_ROLES, Operation


DATABASE_COMMANDS = frozenset({
    "changepassword", "createcachetable", "createsuperuser", "dbshell", "flush",
    "loaddata", "makemigrations", "migrate", "provision_demo_users", "sqlmigrate",
})
migration_operation = ContextVar("migration_operation", default=None)


def refuse_database_lifecycle():
    raise DatabaseGuardError("El ciclo de vida de bases está deshabilitado hasta autorizar un destino.")


def validate_makemigrations(args):
    if environ.get("MYFINNCE_ENABLE_POSTGRESQL", "0") != "0" or "MYFINNCE_MIGRATION_TARGET" in environ:
        refuse_database_lifecycle()
    # El perfil debe quedar determinado antes de inspeccionar sus conexiones.
    for arg in args:
        option = arg.split("=", 1)[0]
        if len(option) > 2 and ("--settings".startswith(option) or "--pythonpath".startswith(option)):
            refuse_database_lifecycle()

    databases = settings.DATABASES
    if not isinstance(databases, Mapping) or "default" not in databases:
        refuse_database_lifecycle()
    for config in databases.values():
        if (
            not isinstance(config, Mapping)
            or config.get("ENGINE") != "django.db.backends.dummy"
            or any(config.get(key, "") != "" for key in ("NAME", "USER", "HOST", "PORT", "PASSWORD"))
            or config.get("OPTIONS", {}) != {}
        ):
            refuse_database_lifecycle()
        test = config.get("TEST", {})
        if (
            not isinstance(test, Mapping)
            or any(test.get(key) is not None for key in ("NAME", "MIRROR", "CHARSET", "COLLATION"))
            or test.get("MIGRATE", True) is not True
        ):
            refuse_database_lifecycle()


def migration_command(command, args):
    target = environ.get("MYFINNCE_MIGRATION_TARGET")
    if target == "azure":
        if (
            environ.get("MYFINNCE_ENABLE_AZURE") != "1"
            or environ.get("MYFINNCE_ENABLE_POSTGRESQL", "0") != "0"
            or command not in ("migrate", "sqlmigrate")
            or environ.get("DJANGO_SETTINGS_MODULE") != "config.settings.azure"
        ):
            refuse_database_lifecycle()
    elif (
        environ.get("MYFINNCE_ENABLE_POSTGRESQL") != "1"
        or target not in MIGRATION_ROLES
        or environ.get("DJANGO_SETTINGS_MODULE") != f"config.settings.{target}"
    ):
        refuse_database_lifecycle()
    if command == "migrate":
        if not args:
            return Operation.DDL
        if args in (["--plan"], ["--check"]):
            return Operation.INSPECT_MIGRATIONS
    elif command == "sqlmigrate":
        if len(args) >= 2 and all(arg and not arg.startswith("-") for arg in args[:2]):
            if args[2:] in ([], ["--backwards"]):
                return Operation.INSPECT_MIGRATIONS
    elif command == "provision_demo_users" and not args:
        return Operation.PROVISION_DEMO_USERS
    refuse_database_lifecycle()


def validate_migration_database():
    from config.postgresql import local_databases

    target = environ["MYFINNCE_MIGRATION_TARGET"]
    if target == "azure":
        from config.azure_database import azure_databases
        expected = azure_databases({})
    else:
        expected = local_databases(target, {})
    if (
        settings.SETTINGS_MODULE != f"config.settings.{target}"
        or settings.MYFINNCE_ENVIRONMENT != target
        or settings.DATABASES != expected
    ):
        refuse_database_lifecycle()


class NoDatabaseTestRunner(DiscoverRunner):
    def setup_databases(self, **kwargs):
        aliases = kwargs.get("aliases")
        if aliases is None or aliases:
            refuse_database_lifecycle()
        return []

    def teardown_databases(self, old_config, **kwargs):
        if old_config != []:
            refuse_database_lifecycle()


class ReuseTestDatabaseRunner(NoDatabaseTestRunner):
    """Reutiliza TEST para casos seriales que revierten sus transacciones."""

    def build_suite(self, *args, **kwargs):
        if self.parallel > 1:
            refuse_database_lifecycle()
        return super().build_suite(*args, **kwargs)

    def get_databases(self, suite):
        for test in iter_test_cases(suite):
            if getattr(test, "databases", None) and (
                not isinstance(test, TestCase)
                or test.fixtures
                or test.available_apps is not None
                or test.serialized_rollback
                or test.reset_sequences
            ):
                refuse_database_lifecycle()
        return super().get_databases(suite)

    def setup_databases(self, **kwargs):
        from .postgresql.base import DatabaseWrapper

        aliases = kwargs.get("aliases")
        if aliases is not None and set(aliases) == {"default"} and self.parallel <= 1:
            connection = connections["default"]
            if isinstance(connection, DatabaseWrapper):
                connection.verify_test_database()
                return []
        return super().setup_databases(**kwargs)
