from importlib import import_module
from runpy import run_path
from unittest.mock import Mock

import psycopg
import pytest
from django.apps import apps
from django.core.checks import run_checks
from django.core.exceptions import ImproperlyConfigured
from django.core.handlers.wsgi import WSGIHandler
from django.db import connections

from config.settings import base


@pytest.fixture(autouse=True)
def connection_spies(monkeypatch):
    spies = []
    for target in (
        "psycopg.connect",
        "psycopg.Connection.connect",
        "psycopg.AsyncConnection.connect",
        "socket.getaddrinfo",
        "socket.socket.connect",
        "socket.socket.connect_ex",
    ):
        spy = Mock(side_effect=AssertionError(f"Intento de conexión mediante {target}"))
        monkeypatch.setattr(target, spy)
        spies.append(spy)
    yield
    for spy in spies:
        spy.assert_not_called()


@pytest.mark.parametrize("profile", ["development", "test", "azure"])
def test_profiles_disable_database_connections(profile):
    settings = import_module(f"config.settings.{profile}")

    assert settings.MYFINNCE_ENVIRONMENT == profile
    assert set(settings.DATABASES) == {"default"}
    database = settings.DATABASES["default"]
    assert database["ENGINE"] == "django.db.backends.dummy"
    assert all(not database.get(key) for key in ("NAME", "HOST", "PORT", "USER"))
    assert not database.get("TEST", {}).get("NAME")


def test_database_environment_overrides_do_not_enable_persistence(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://example.invalid/placeholder")
    monkeypatch.setenv("PGHOST", "example.invalid")
    monkeypatch.setenv("PGDATABASE", "placeholder")

    assert run_path(base.__file__)["DATABASES"] == {
        "default": {"ENGINE": "django.db.backends.dummy"},
    }


def test_wsgi_loads_registered_modules_and_passes_django_checks():
    from config.wsgi import application

    assert isinstance(application, WSGIHandler)
    assert {app.name for app in apps.get_app_configs()} == {
        "django.contrib.contenttypes",
        "django.contrib.auth",
        "django.contrib.sessions",
        "rest_framework",
        "apps.users",
        "apps.accounts",
        "apps.categories",
        "apps.transactions",
        "apps.dashboard",
    }
    assert psycopg.pq.__impl__ == "binary"
    assert run_checks() == []


def test_dummy_refuses_database_access_even_with_pytest_blocker_removed(django_db_blocker):
    database = connections["default"]
    assert database.vendor == "unknown"
    with django_db_blocker.unblock(), pytest.raises(ImproperlyConfigured):
        database.cursor()
    assert database.connection is None


def test_loads_explicit_hosts_and_key_from_process_environment(monkeypatch):
    monkeypatch.setenv("DJANGO_SECRET_KEY", "clave-ficticia-de-prueba")
    monkeypatch.setenv("DJANGO_ALLOWED_HOSTS", " localhost, , example.invalid ")

    settings = run_path(base.__file__)

    assert settings["SECRET_KEY"] == "clave-ficticia-de-prueba"
    assert settings["ALLOWED_HOSTS"] == ["localhost", "example.invalid"]


def test_requires_secret_key(monkeypatch):
    monkeypatch.delenv("DJANGO_SECRET_KEY", raising=False)

    with pytest.raises(ImproperlyConfigured, match="DJANGO_SECRET_KEY"):
        run_path(base.__file__)


def test_rejects_wildcard_hosts(monkeypatch):
    monkeypatch.setenv("DJANGO_ALLOWED_HOSTS", "localhost,*")

    with pytest.raises(ImproperlyConfigured, match="DJANGO_ALLOWED_HOSTS"):
        run_path(base.__file__)
