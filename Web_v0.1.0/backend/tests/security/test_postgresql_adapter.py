import sys
import unittest
from importlib.util import find_spec, module_from_spec
from os import environ
from runpy import run_module
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import psycopg
import pytest
from django.db.utils import ConnectionHandler
from django.test import TestCase, TransactionTestCase
from django.utils.functional import SimpleLazyObject

from config.database_guard import DatabaseGuardError, Operation
from config.database_tools import ReuseTestDatabaseRunner, migration_operation
from config.postgresql import local_databases
from config.postgresql.base import IDENTITY_SQL
from manage import main


@pytest.fixture
def backend_case(monkeypatch, django_db_blocker):
    monkeypatch.setenv("MYFINNCE_ENABLE_POSTGRESQL", "1")
    databases = local_databases("test", {})
    monkeypatch.setattr("config.postgresql.base.settings", SimpleNamespace(
        DATABASES=databases, MYFINNCE_ENVIRONMENT="test",
    ))
    backend = ConnectionHandler(databases)["default"]
    raw = MagicMock()
    connect = Mock(return_value=raw)
    monkeypatch.setattr(backend, "Database", SimpleNamespace(**{**vars(psycopg), "connect": connect}))
    monkeypatch.setattr(backend, "init_connection_state", Mock())
    secret = Mock(wraps=environ.get)
    monkeypatch.setattr("config.postgresql.base.environ", SimpleNamespace(get=secret))
    monkeypatch.setenv("MYFINNCE_TEST_APP_PASSWORD", "valor-ficticio-unitario")
    with django_db_blocker.unblock():
        yield backend, raw, connect, secret


def identity_cursor(raw, **overrides):
    fields = {
        "address": "127.0.0.1", "server_id": "2222222222222222222", "port": 5432,
        "database": "myfinnce_test", "schema": "myfinnce_app", "role": "test_app",
        "session_role": "test_app", "search_path": ["myfinnce_app"], "marker": "myfinnce-test-ac02",
    }
    fields.update(overrides)
    cursor = raw.cursor.return_value.__enter__.return_value
    cursor.fetchone.side_effect = [tuple(fields.values()), None]
    return cursor


def test_django_receives_verified_connection_and_reverifies_on_reconnect(backend_case):
    backend, raw, connect, secret = backend_case
    cursor = identity_cursor(raw)

    def assert_unpublished(sql):
        assert backend.connection is None
        assert sql == IDENTITY_SQL

    cursor.execute.side_effect = assert_unpublished
    backend.ensure_connection()
    assert backend.connection is raw
    backend.init_connection_state.assert_called_once_with()
    assert connect.call_args.kwargs | {"password": "oculto"} == {
        **{key: connect.call_args.kwargs[key] for key in ("cursor_factory", "context")},
        "host": "127.0.0.1", "hostaddr": "127.0.0.1", "port": 5432, "dbname": "myfinnce_test",
        "user": "test_app", "password": "oculto", "require_auth": "scram-sha-256", "connect_timeout": 5,
        "autocommit": True, "client_encoding": "UTF8", "prepare_threshold": None,
    }
    assert secret.call_args.args == ("MYFINNCE_TEST_APP_PASSWORD",)
    backend.close()
    raw.close.assert_called_once_with()

    next_connection = MagicMock()
    connect.return_value = next_connection
    identity_cursor(next_connection, marker="myfinnce-dev-ac02")
    with pytest.raises(DatabaseGuardError, match="marcador"):
        backend.ensure_connection()
    assert backend.connection is None
    assert connect.call_count == 2
    next_connection.close.assert_called_once_with()
    backend.init_connection_state.assert_called_once_with()


@pytest.mark.parametrize("key,value", [
    ("NAME", "myfinnce_db"), ("NAME", "myfinnce_dev"), ("HOST", "127.0.0.2"),
    ("USER", "dev_app"), ("USER", "test_migrate"), ("PORT", 55433),
    ("TEST", {"NAME": "myfinnce_dev"}), ("OPTIONS", {"service": "otro"}),
    ("PASSWORD", "valor-ficticio"),
])
def test_invalid_django_configuration_cannot_read_secret_or_connect(backend_case, key, value):
    backend, _, connect, secret = backend_case
    backend.settings_dict[key] = value
    with pytest.raises(DatabaseGuardError):
        backend.ensure_connection()
    assert [call.args for call in secret.call_args_list] == [("MYFINNCE_ENABLE_POSTGRESQL",)]
    connect.assert_not_called()


@pytest.mark.parametrize("field,value", [
    ("address", "127.0.0.2"), ("server_id", "0"), ("port", 55433),
    ("database", "myfinnce_dev"), ("schema", "public"), ("role", "dev_app"),
    ("session_role", "test_owner"), ("search_path", ["myfinnce_app", "public"]),
    ("marker", "myfinnce-dev-ac02"),
])
def test_wrong_identity_is_closed_before_django_initialization(backend_case, field, value):
    backend, raw, _, _ = backend_case
    identity_cursor(raw, **{field: value})
    with pytest.raises(DatabaseGuardError):
        backend.ensure_connection()
    raw.close.assert_called_once_with()
    assert backend.connection is None
    backend.init_connection_state.assert_not_called()


@pytest.mark.parametrize("rows", [[None], [("fila",), ("duplicada",)]])
def test_missing_or_duplicate_marker_fails_closed(backend_case, rows):
    backend, raw, _, _ = backend_case
    raw.cursor.return_value.__enter__.return_value.fetchone.side_effect = rows
    with pytest.raises(DatabaseGuardError, match="verificar"):
        backend.ensure_connection()
    raw.close.assert_called_once_with()
    assert backend.connection is None


def test_missing_secret_does_not_open_driver(backend_case, monkeypatch):
    backend, _, connect, _ = backend_case
    monkeypatch.delenv("MYFINNCE_TEST_APP_PASSWORD")
    with pytest.raises(DatabaseGuardError, match="credencial del rol autorizado"):
        backend.ensure_connection()
    connect.assert_not_called()


def test_dev_uses_only_its_own_login_and_marker(backend_case, monkeypatch):
    backend, raw, connect, secret = backend_case
    backend.settings_dict.update(NAME="myfinnce_dev", USER="dev_app", TEST={"NAME": None})
    monkeypatch.setattr("config.postgresql.base.settings.MYFINNCE_ENVIRONMENT", "development")
    monkeypatch.setenv("MYFINNCE_DEV_APP_PASSWORD", "otra-credencial-ficticia")
    identity_cursor(raw, database="myfinnce_dev", role="dev_app", session_role="dev_app", marker="myfinnce-dev-ac02")

    backend.ensure_connection()

    assert backend.connection is raw
    assert secret.call_args.args == ("MYFINNCE_DEV_APP_PASSWORD",)
    assert connect.call_args.kwargs["dbname"] == "myfinnce_dev"
    assert connect.call_args.kwargs["user"] == "dev_app"
    backend.close()


def test_profiles_only_enable_explicit_local_destinations(monkeypatch):
    monkeypatch.setenv("MYFINNCE_ENABLE_POSTGRESQL", "1")
    for profile in ("development", "test", "azure"):
        monkeypatch.delitem(sys.modules, f"config.settings.{profile}", raising=False)
    dev = run_module("config.settings.development")["DATABASES"]["default"]
    test = run_module("config.settings.test")
    assert dev == {
        "ENGINE": "config.postgresql", "HOST": "127.0.0.1", "PORT": 5432,
        "NAME": "myfinnce_dev", "USER": "dev_app",
    }
    assert test["DATABASES"]["default"]["TEST"] == {"NAME": "myfinnce_test"}
    assert test["TEST_RUNNER"] == "config.database_tools.ReuseTestDatabaseRunner"
    assert run_module("config.settings.azure")["DATABASES"]["default"]["ENGINE"] == "django.db.backends.dummy"


@pytest.mark.parametrize(
    ("profile", "role", "database", "marker", "command", "collect_sql"),
    [
        ("test", "test_migrate", "myfinnce_test", "myfinnce-test-ac02", ["sqlmigrate", "users", "0001_initial"], True),
        ("development", "dev_migrate", "myfinnce_dev", "myfinnce-dev-ac02", ["migrate"], False),
    ],
)
def test_manage_opens_schema_editor_only_with_verified_migrator(
    backend_case, monkeypatch, profile, role, database, marker, command, collect_sql,
):
    backend, raw, connect, _ = backend_case
    profile_module = f"config.settings.{profile}"
    monkeypatch.setenv("MYFINNCE_MIGRATION_TARGET", profile)
    monkeypatch.setenv("DJANGO_SETTINGS_MODULE", profile_module)
    monkeypatch.setenv(f"MYFINNCE_{role.upper()}_PASSWORD", "credencial-ficticia")

    def load_profile():
        spec = find_spec(profile_module)
        profile_settings = module_from_spec(spec)
        spec.loader.exec_module(profile_settings)
        profile_settings.SETTINGS_MODULE = profile_module
        return profile_settings

    monkeypatch.setattr("config.database_tools.settings", SimpleLazyObject(load_profile))
    monkeypatch.setattr("config.postgresql.base.settings.MYFINNCE_ENVIRONMENT", profile)
    cursor = identity_cursor(raw, database=database, role=role, session_role=role, marker=marker)

    def dispatch(argv):
        databases = local_databases(profile, {})
        backend.settings_dict.update(databases["default"])
        if profile != "test":
            backend.settings_dict["TEST"] = {}
        assert backend.settings_dict["NAME"] == database
        assert backend.settings_dict["USER"] == role
        editor = backend.schema_editor(collect_sql=collect_sql)
        assert editor.collect_sql is collect_sql
        assert editor.connection is backend
        cursor.execute.assert_called_once_with(IDENTITY_SQL)

    monkeypatch.setattr("manage.execute_from_command_line", dispatch)
    monkeypatch.setattr("manage.connections.close_all", backend.close)
    main(["manage.py", *command])
    connect.assert_called_once()
    assert connect.call_args.kwargs["user"] == role
    assert connect.call_args.kwargs["dbname"] == database
    assert backend.connection is None
    assert migration_operation.get() is None


def test_migration_schema_editor_refuses_app_role_and_wrong_marker(backend_case, monkeypatch):
    backend, raw, connect, _ = backend_case
    monkeypatch.setenv("MYFINNCE_MIGRATION_TARGET", "test")
    monkeypatch.setenv("MYFINNCE_TEST_MIGRATE_PASSWORD", "credencial-ficticia")
    token = migration_operation.set(Operation.DDL)
    try:
        with pytest.raises(DatabaseGuardError, match="inequívoca"):
            backend.schema_editor()
        connect.assert_not_called()

        backend.settings_dict["USER"] = "test_migrate"
        identity_cursor(raw, role="test_migrate", session_role="test_migrate", marker="myfinnce-dev-ac02")
        with pytest.raises(DatabaseGuardError, match="marcador"):
            backend.schema_editor()
        assert backend.connection is None
        raw.close.assert_called_once_with()
    finally:
        migration_operation.reset(token)


def test_migration_inspection_refuses_write_mode_and_migrator_has_no_regular_profile(backend_case, monkeypatch):
    backend, _, connect, _ = backend_case
    monkeypatch.setenv("MYFINNCE_MIGRATION_TARGET", "test")
    with pytest.raises(DatabaseGuardError, match="deshabilitado"):
        local_databases("test", {})

    token = migration_operation.set(Operation.INSPECT_MIGRATIONS)
    try:
        with pytest.raises(DatabaseGuardError, match="deshabilitado"):
            backend.schema_editor()
        connect.assert_not_called()
    finally:
        migration_operation.reset(token)


def test_runner_reuses_only_verified_test_and_blocks_other_operations(backend_case, monkeypatch):
    backend, raw, connect, _ = backend_case
    monkeypatch.setattr("config.database_tools.connections", {"default": backend})
    identity_cursor(raw)
    runner = ReuseTestDatabaseRunner()
    assert runner.setup_databases(aliases={"default": False}) == []
    runner.teardown_databases([])
    raw.close.assert_called_once_with()
    assert backend.connection is None

    forbidden = (
        lambda: runner.setup_databases(aliases={"other": False}),
        lambda: ReuseTestDatabaseRunner(parallel=2).build_suite(),
        lambda: runner.get_databases(unittest.TestSuite([TransactionTestCase()])),
        backend.creation.create_test_db, backend.creation.clone_test_db, backend.creation.destroy_test_db,
        backend.ops.sql_flush, backend.ops.execute_sql_flush, backend._nodb_cursor, backend.schema_editor,
    )
    for operation in forbidden:
        with pytest.raises(DatabaseGuardError, match="deshabilitado"):
            operation()
    assert runner.get_databases(unittest.TestSuite([TestCase()])) == {"default": False}
    monkeypatch.setattr("config.postgresql.base.settings.MYFINNCE_ENVIRONMENT", "development")
    with pytest.raises(DatabaseGuardError, match="limitada a TEST"):
        runner.setup_databases(aliases={"default": False})
    connect.assert_called_once()
