from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from django.test.utils import get_runner

from config.database_guard import DatabaseGuardError, Operation
from config.database_tools import NoDatabaseTestRunner, migration_operation
from manage import main


@pytest.mark.parametrize("command", ["migrate", "flush", "loaddata", "dbshell"])
def test_admin_aborts_before_django_dispatch(command, monkeypatch):
    dispatch = Mock()
    monkeypatch.setattr("manage.execute_from_command_line", dispatch)

    with pytest.raises(SystemExit, match="deshabilitado"):
        main(["manage.py", command, "--database=default"])
    dispatch.assert_not_called()


@pytest.mark.parametrize("args", [["users"], ["--check", "--dry-run"]])
def test_makemigrations_dispatches_with_all_aliases_dummy(monkeypatch, args):
    monkeypatch.setenv("MYFINNCE_ENABLE_POSTGRESQL", "0")
    databases = {
        "default": {"ENGINE": "django.db.backends.dummy"},
        "other": {"ENGINE": "django.db.backends.dummy"},
    }
    monkeypatch.setattr("config.database_tools.settings", SimpleNamespace(DATABASES=databases))
    dispatch = Mock()
    monkeypatch.setattr("manage.execute_from_command_line", dispatch)

    argv = ["manage.py", "makemigrations", *args]
    main(argv)

    dispatch.assert_called_once_with(argv)


@pytest.mark.parametrize(
    ("enabled", "other", "args"),
    [
        ("1", {"ENGINE": "django.db.backends.dummy"}, []),
        ("unknown", {"ENGINE": "django.db.backends.dummy"}, []),
        ("0", {"ENGINE": "config.postgresql"}, []),
        ("0", {"ENGINE": "django.db.backends.sqlite3"}, ["--check", "--dry-run"]),
        ("0", {"ENGINE": "django.db.backends.dummy", "HOST": "127.0.0.1"}, []),
        ("0", {"ENGINE": "django.db.backends.dummy", "TEST": {"NAME": "otro"}}, []),
        ("0", {}, []),
        ("0", {"ENGINE": "django.db.backends.dummy"}, ["--set=config.settings.test"]),
    ],
)
def test_makemigrations_blocks_real_or_ambiguous_settings(
    monkeypatch, enabled, other, args,
):
    monkeypatch.setenv("MYFINNCE_ENABLE_POSTGRESQL", enabled)
    databases = {"default": {"ENGINE": "django.db.backends.dummy"}, "other": other}
    monkeypatch.setattr("config.database_tools.settings", SimpleNamespace(DATABASES=databases))
    dispatch = Mock()
    monkeypatch.setattr("manage.execute_from_command_line", dispatch)

    with pytest.raises(SystemExit, match="deshabilitado"):
        main(["manage.py", "makemigrations", *args])
    dispatch.assert_not_called()


@pytest.mark.parametrize(
    ("args", "operation"),
    [
        (["migrate"], Operation.DDL),
        (["migrate", "--plan"], Operation.INSPECT_MIGRATIONS),
        (["migrate", "--check"], Operation.INSPECT_MIGRATIONS),
        (["sqlmigrate", "users", "0001_initial"], Operation.INSPECT_MIGRATIONS),
        (["sqlmigrate", "users", "0001_initial", "--backwards"], Operation.INSPECT_MIGRATIONS),
        (["provision_demo_users"], Operation.PROVISION_DEMO_USERS),
    ],
)
def test_migration_commands_scope_and_close_connections_even_on_failure(monkeypatch, args, operation):
    monkeypatch.setenv("MYFINNCE_ENABLE_POSTGRESQL", "1")
    monkeypatch.setenv("MYFINNCE_MIGRATION_TARGET", "test")
    monkeypatch.setenv("DJANGO_SETTINGS_MODULE", "config.settings.test")

    def fail_after_dispatch(argv):
        assert argv == ["manage.py", *args]
        assert migration_operation.get() is operation
        raise RuntimeError("Fallo simulado")

    close_all = Mock()
    monkeypatch.setattr("manage.validate_migration_database", Mock())
    monkeypatch.setattr("manage.connections.close_all", close_all)
    monkeypatch.setattr("manage.execute_from_command_line", fail_after_dispatch)
    with pytest.raises(RuntimeError, match="simulado"):
        main(["manage.py", *args])

    close_all.assert_called_once_with()
    assert migration_operation.get() is None


@pytest.mark.parametrize(
    ("profile", "args"),
    [
        ("development", ["migrate"]),
        ("test", ["migrate", "--fake-initial"]),
        ("test", ["migrate", "users", "zero"]),
        ("test", ["sqlmigrate", "users", "0001_initial", "--database=other"]),
        ("test", ["provision_demo_users", "--database=other"]),
        ("test", ["flush"]),
    ],
)
def test_migration_context_rejects_other_profiles_and_operations(monkeypatch, profile, args):
    monkeypatch.setenv("MYFINNCE_ENABLE_POSTGRESQL", "1")
    monkeypatch.setenv("MYFINNCE_MIGRATION_TARGET", "test")
    monkeypatch.setenv("DJANGO_SETTINGS_MODULE", f"config.settings.{profile}")
    dispatch = Mock()
    monkeypatch.setattr("manage.execute_from_command_line", dispatch)

    with pytest.raises(SystemExit, match="deshabilitado"):
        main(["manage.py", *args])
    dispatch.assert_not_called()


def test_migrate_rejects_effective_backend_outside_the_guard(monkeypatch):
    monkeypatch.setenv("MYFINNCE_ENABLE_POSTGRESQL", "1")
    monkeypatch.setenv("MYFINNCE_MIGRATION_TARGET", "test")
    monkeypatch.setenv("DJANGO_SETTINGS_MODULE", "config.settings.test")
    monkeypatch.setattr("config.database_tools.settings", SimpleNamespace(
        SETTINGS_MODULE="config.settings.test",
        MYFINNCE_ENVIRONMENT="test",
        DATABASES={"default": {"ENGINE": "django.db.backends.postgresql"}},
    ))
    dispatch = Mock()
    monkeypatch.setattr("manage.execute_from_command_line", dispatch)

    with pytest.raises(SystemExit, match="deshabilitado"):
        main(["manage.py", "migrate"])
    dispatch.assert_not_called()
    assert migration_operation.get() is None


def test_discover_runner_blocks_database_lifecycle(settings, monkeypatch):
    setup, teardown = Mock(), Mock()
    monkeypatch.setattr("django.test.runner._setup_databases", setup)
    monkeypatch.setattr("django.test.runner._teardown_databases", teardown)
    assert get_runner(settings) is NoDatabaseTestRunner
    runner = get_runner(settings)(parallel=2)

    assert runner.setup_databases(aliases={}) == []
    runner.teardown_databases([])
    with pytest.raises(DatabaseGuardError, match="deshabilitado"):
        runner.setup_databases(aliases={"default": False})
    with pytest.raises(DatabaseGuardError, match="deshabilitado"):
        runner.setup_databases()
    with pytest.raises(DatabaseGuardError, match="deshabilitado"):
        runner.teardown_databases([("base ficticia", True)])
    setup.assert_not_called()
    teardown.assert_not_called()


def test_pytest_django_cannot_provision_database(request, monkeypatch):
    setup, teardown = Mock(), Mock()
    monkeypatch.setattr("django.test.utils.setup_databases", setup)
    monkeypatch.setattr("django.test.utils.teardown_databases", teardown)

    with pytest.raises(DatabaseGuardError, match="deshabilitado"):
        request.getfixturevalue("django_db_setup")
    setup.assert_not_called()
    teardown.assert_not_called()
