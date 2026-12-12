from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.signals import user_logged_in
from django.contrib.auth.models import update_last_login
from django.test import Client


pytestmark = pytest.mark.usefixtures("session_without_database")
START = datetime(2026, 12, 9, 15, tzinfo=timezone.utc)
LOGIN = {"email": "a@example.invalid", "password": "ficticia-solo-pruebas"}


@pytest.fixture
def session_without_database(settings, monkeypatch):
    settings.SESSION_ENGINE = "django.contrib.sessions.backends.cache"
    settings.ALLOWED_HOSTS = ["testserver"]
    user_model = get_user_model()
    user = user_model(email=LOGIN["email"], name="Titular A")
    user.set_password(LOGIN["password"])
    monkeypatch.setattr(user_model.objects, "get_by_natural_key", lambda email: user)
    monkeypatch.setattr(user_model._default_manager, "get", lambda **kwargs: user)
    user_logged_in.disconnect(dispatch_uid="update_last_login")
    yield user
    user_logged_in.connect(update_last_login, dispatch_uid="update_last_login")


def csrf(client):
    return client.get("/api/v1/auth/csrf/").json()["csrf_token"]


def post(client, path, data, token=None, **headers):
    if token:
        headers["HTTP_X_CSRFTOKEN"] = token
    return client.post(f"/api/v1/{path}/", data, content_type="application/json", **headers)


def login(client, token):
    response = post(client, "auth/login", LOGIN, token)
    assert response.status_code == 200, response.content
    return response


def test_csrf_rotation_session_cookies_and_server_logout():
    client = Client(enforce_csrf_checks=True)
    assert client.get("/api/v1/auth/csrf/", HTTP_ORIGIN="https://other.invalid").status_code == 403
    token = csrf(client)
    original_secret = client.cookies["csrftoken"].value
    assert post(client, "auth/login", LOGIN).status_code == 403
    assert post(client, "auth/login", LOGIN, token, HTTP_ORIGIN="https://other.invalid").status_code == 403
    response = login(client, token)
    cookie = response.cookies["sessionid"]
    assert cookie["secure"] and cookie["httponly"] and cookie["samesite"] == "Lax"
    assert not cookie["domain"] and client.cookies["csrftoken"].value != original_secret
    assert client.get("/api/v1/users/me/").json() == response.json()
    assert post(client, "auth/logout", {}, token).json()["error"]["code"] == "csrf_failed"
    assert post(client, "auth/logout", {}, csrf(client)).status_code == 204
    client.cookies["sessionid"] = cookie.value
    denied = client.get("/api/v1/users/me/")
    assert denied.status_code == 401
    assert denied["WWW-Authenticate"] == "Session"
    assert denied["X-Request-ID"] == denied.json()["error"]["request_id"]
    assert "no-store" in denied["Cache-Control"]


def test_disabled_registration_and_login_error_shape():
    client = Client(enforce_csrf_checks=True)
    token = csrf(client)
    invalid = post(client, "auth/login", {**LOGIN, "password": "incorrecta"}, token)
    assert invalid.status_code == 401 and invalid.json()["error"]["code"] == "invalid_credentials"
    assert invalid["WWW-Authenticate"] == "Session"
    assert post(client, "auth/login", {**LOGIN, "owner": "x"}, token).status_code == 400
    assert post(client, "auth/register", {}, token).json()["error"]["code"] == "not_found"


def test_idle_and_absolute_deadlines_distinguish_polling_from_activity():
    client = Client(enforce_csrf_checks=True)
    with patch("apps.users.authentication.timezone.now", return_value=START) as now:
        login(client, csrf(client))
        now.return_value = START + timedelta(minutes=59, seconds=59)
        assert client.get("/api/v1/users/me/").status_code == 200
        now.return_value = START + timedelta(minutes=60)
        assert client.get("/api/v1/users/me/").status_code == 401
        now.return_value = START
        login(client, csrf(client))
        for minutes in range(20, 480, 20):
            now.return_value = START + timedelta(minutes=minutes)
            assert client.get("/api/v1/users/me/", HTTP_X_MYFINNCE_ACTIVITY="1").status_code == 200
        now.return_value = START + timedelta(hours=8)
        assert client.get("/api/v1/users/me/", HTTP_X_MYFINNCE_ACTIVITY="1").status_code == 401


def test_inactive_account_invalidates_current_session(session_without_database):
    client = Client(enforce_csrf_checks=True)
    login(client, csrf(client))
    session_without_database.is_active = False
    assert client.get("/api/v1/users/me/").status_code == 401
    session_without_database.is_active = True
    assert client.get("/api/v1/users/me/").status_code == 401


@pytest.mark.parametrize(("method", "path"), [
    ("post", "categories/"),
    ("patch", "categories/00000000-0000-0000-0000-000000000001/"),
    ("patch", "accounts/00000000-0000-0000-0000-000000000001/"),
])
def test_catalog_writes_require_csrf_before_touching_persistence(method, path):
    client = Client(enforce_csrf_checks=True)
    login(client, csrf(client))
    response = getattr(client, method)(f"/api/v1/{path}", {}, content_type="application/json")
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "csrf_failed"


def test_login_limit_preserves_csrf_and_returns_retry_after(settings):
    from rest_framework.exceptions import Throttled

    settings.LOGIN_RATE_LIMIT_ENABLED = True
    client = Client(enforce_csrf_checks=True)
    with patch("apps.users.views.authenticate_with_limit", side_effect=Throttled(wait=300)) as authenticate:
        assert post(client, "auth/login", LOGIN).status_code == 403
        authenticate.assert_not_called()
        for email in (LOGIN["email"], "unknown@example.invalid"):
            response = post(client, "auth/login", {**LOGIN, "email": email}, csrf(client))
            assert response.status_code == 429
            assert response["Retry-After"] == "300"
            assert response["Cache-Control"] == "no-store, private"
            assert response.json()["error"]["code"] == "throttled"
