from unittest.mock import Mock

import pytest

from config.database_tools import refuse_database_lifecycle


@pytest.fixture(scope="session")
def django_db_setup():
    refuse_database_lifecycle()


@pytest.fixture(scope="session", autouse=True)
def no_real_database_activity():
    targets = (
        "django.db.backends.postgresql.base.DatabaseWrapper.get_new_connection",
        "django.db.backends.postgresql.base.DatabaseWrapper.create_cursor",
        "psycopg.connect",
        "psycopg.Connection.connect",
        "psycopg.AsyncConnection.connect",
        "psycopg.generators.connect_start",
        "psycopg.Cursor.execute",
        "psycopg.AsyncCursor.execute",
        "socket.getaddrinfo",
        "socket.socket.connect",
        "socket.socket.connect_ex",
    )
    with pytest.MonkeyPatch.context() as monkeypatch:
        spies = []
        for target in targets:
            spy = Mock(side_effect=AssertionError(f"Actividad real prohibida mediante {target}"))
            monkeypatch.setattr(target, spy)
            spies.append(spy)
        yield
        for spy in spies:
            spy.assert_not_called()
