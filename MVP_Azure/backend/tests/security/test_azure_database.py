from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import psycopg
import pytest
from django.db.utils import ConnectionHandler

from config.azure_database import (
    AZURE_HOST, AZURE_DATABASE, AZURE_SERVER_ID, AZURE_MARKER,
    AZURE_IDENTITY_SQL, azure_databases,
)
from config.database_guard import DatabaseGuardError, Operation
from config.database_tools import migration_command, migration_operation


@pytest.fixture
def azure_case(monkeypatch, django_db_blocker, tmp_path):
    monkeypatch.setenv("MYFINNCE_ENABLE_POSTGRESQL", "0")
    monkeypatch.setenv("MYFINNCE_ENABLE_AZURE", "1")
    monkeypatch.setenv("DJANGO_SETTINGS_MODULE", "config.settings.azure")
    monkeypatch.setenv("MYFINNCE_AZURE_APP_PASSWORD", "unit-test-only")
    ca = tmp_path / "mock-ca.pem"
    ca.write_text("mock only, no network")
    monkeypatch.setenv("MYFINNCE_AZURE_CA_FILE", str(ca))
    databases = azure_databases({})
    monkeypatch.setattr("config.postgresql.base.settings", SimpleNamespace(
        DATABASES=databases, MYFINNCE_ENVIRONMENT="azure",
        SETTINGS_MODULE="config.settings.azure",
    ))
    backend = ConnectionHandler(databases)["default"]
    raw = MagicMock()
    driver = Mock(return_value=raw)
    monkeypatch.setattr(backend, "Database", SimpleNamespace(**{
        **vars(psycopg), "connect": driver,
    }))
    monkeypatch.setattr(backend, "init_connection_state", Mock())
    with django_db_blocker.unblock():
        yield backend, raw, driver, ca


def set_identity(raw, **overrides):
    row = dict(server=AZURE_SERVER_ID, port=5432, database=AZURE_DATABASE,
               schema="myfinnce_app", role="azure_app", session="azure_app",
               search_path=["myfinnce_app"], marker=AZURE_MARKER, tls=True)
    row.update(overrides)
    cursor = raw.cursor.return_value.__enter__.return_value
    cursor.fetchone.side_effect = [tuple(row.values()), None]
    return cursor


def test_azure_requires_verified_tls_and_identity(azure_case):
    backend, raw, driver, ca = azure_case
    cursor = set_identity(raw)
    backend.ensure_connection()
    assert backend.connection is raw
    cursor.execute.assert_called_once_with(AZURE_IDENTITY_SQL)
    kwargs = driver.call_args.kwargs
    assert kwargs["host"] == AZURE_HOST
    assert kwargs["dbname"] == AZURE_DATABASE
    assert kwargs["user"] == "azure_app"
    assert kwargs["sslmode"] == "verify-full"
    assert kwargs["sslrootcert"] == str(ca)
    assert kwargs["gssencmode"] == "disable"
    assert kwargs["require_auth"] == "scram-sha-256"
    assert "hostaddr" not in kwargs
    backend.close()


@pytest.mark.parametrize("key,value", [
    ("HOST", "127.0.0.1"), ("HOST", "other.example.invalid"),
    ("NAME", "myfinnce_db"), ("NAME", "myfinnce_dev"),
    ("USER", "myfinnceadmin"), ("USER", "azure_migrate"),
    ("PORT", 5433), ("OPTIONS", {"sslmode": "disable"}),
    ("PASSWORD", "unexpected"),
])
def test_azure_wrong_destination_never_connects(azure_case, key, value):
    backend, _, driver, _ = azure_case
    backend.settings_dict[key] = value
    with pytest.raises(DatabaseGuardError):
        backend.ensure_connection()
    driver.assert_not_called()


@pytest.mark.parametrize("key,value", [
    ("server", "2222222222222222222"), ("marker", "myfinnce-dev-ac02"),
    ("database", "myfinnce_dev"), ("port", 5433),
    ("schema", "public"), ("session", "myfinnceadmin"),
    ("role", "azure_migrate"), ("search_path", ["public", "myfinnce_app"]),
    ("tls", False),
])
def test_azure_wrong_identity_closes_before_django(azure_case, key, value):
    backend, raw, _, _ = azure_case
    set_identity(raw, **{key: value})
    with pytest.raises(DatabaseGuardError):
        backend.ensure_connection()
    assert backend.connection is None
    raw.close.assert_called_once()
    backend.init_connection_state.assert_not_called()


def test_azure_missing_ca_never_connects(azure_case, monkeypatch):
    backend, _, driver, _ = azure_case
    monkeypatch.delenv("MYFINNCE_AZURE_CA_FILE")
    with pytest.raises(DatabaseGuardError, match="CA file"):
        backend.ensure_connection()
    driver.assert_not_called()


def test_azure_override_never_connects(azure_case, monkeypatch):
    backend, _, driver, _ = azure_case
    monkeypatch.setenv("PGSSLMODE", "disable")
    with pytest.raises(DatabaseGuardError):
        backend.ensure_connection()
    driver.assert_not_called()


def test_azure_opt_in_and_role_selection(monkeypatch):
    monkeypatch.delenv("MYFINNCE_ENABLE_AZURE", raising=False)
    dummy = {"default": {"ENGINE": "django.db.backends.dummy"}}
    assert azure_databases(dummy) == dummy
    monkeypatch.setenv("MYFINNCE_ENABLE_AZURE", "1")
    monkeypatch.setenv("MYFINNCE_ENABLE_POSTGRESQL", "1")
    with pytest.raises(DatabaseGuardError):
        azure_databases(dummy)
    monkeypatch.setenv("MYFINNCE_ENABLE_POSTGRESQL", "0")
    assert azure_databases(dummy)["default"]["USER"] == "azure_app"
    monkeypatch.setenv("MYFINNCE_MIGRATION_TARGET", "azure")
    monkeypatch.setenv("DJANGO_SETTINGS_MODULE", "config.settings.azure")
    with pytest.raises(DatabaseGuardError):
        azure_databases(dummy)
    token = migration_operation.set(migration_command("migrate", []))
    try:
        assert azure_databases(dummy)["default"]["USER"] == "azure_migrate"
    finally:
        migration_operation.reset(token)


@pytest.mark.parametrize("command,args", [
    ("provision_demo_users", []), ("flush", []), ("migrate", ["--fake"]),
    ("migrate", ["users", "zero"]), ("migrate", ["--database=other"]),
])
def test_azure_migration_rejects_other_operations(monkeypatch, command, args):
    monkeypatch.setenv("MYFINNCE_ENABLE_AZURE", "1")
    monkeypatch.setenv("MYFINNCE_ENABLE_POSTGRESQL", "0")
    monkeypatch.setenv("MYFINNCE_MIGRATION_TARGET", "azure")
    monkeypatch.setenv("DJANGO_SETTINGS_MODULE", "config.settings.azure")
    with pytest.raises(DatabaseGuardError):
        migration_command(command, args)


def test_azure_runtime_cannot_open_schema_editor(azure_case):
    backend, _, driver, _ = azure_case
    with pytest.raises(DatabaseGuardError):
        backend.schema_editor()
    driver.assert_not_called()


def test_azure_migrate_dispatch_uses_verified_migrator(azure_case, monkeypatch):
    from importlib.util import find_spec, module_from_spec
    from django.utils.functional import SimpleLazyObject
    from manage import main

    backend, raw, driver, _ = azure_case
    monkeypatch.setenv("MYFINNCE_MIGRATION_TARGET", "azure")
    monkeypatch.setenv("MYFINNCE_AZURE_MIGRATE_PASSWORD", "unit-test-migration-only")

    def load_profile():
        spec = find_spec("config.settings.azure")
        profile = module_from_spec(spec)
        spec.loader.exec_module(profile)
        profile.SETTINGS_MODULE = "config.settings.azure"
        return profile

    monkeypatch.setattr("config.database_tools.settings", SimpleLazyObject(load_profile))
    cursor = set_identity(raw, role="azure_migrate", session="azure_migrate")

    def dispatch(argv):
        databases = azure_databases({})
        backend.settings_dict.update(databases["default"])
        assert backend.settings_dict["USER"] == "azure_migrate"
        assert backend.schema_editor().connection is backend
        cursor.execute.assert_called_once_with(AZURE_IDENTITY_SQL)

    monkeypatch.setattr("manage.execute_from_command_line", dispatch)
    monkeypatch.setattr("manage.connections.close_all", backend.close)
    main(["manage.py", "migrate"])
    assert driver.call_args.kwargs["user"] == "azure_migrate"
    assert backend.connection is None
    assert migration_operation.get() is None
