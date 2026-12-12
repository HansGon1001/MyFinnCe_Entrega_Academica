from unittest.mock import patch, MagicMock
from uuid import uuid4

import pytest
from django.test import Client
from django.contrib.auth.hashers import check_password
from rest_framework.exceptions import Throttled
from config.api import ApiError
from apps.users.registration import register_user

PAYLOAD = {"name": "Evaluador ficticio", "email": "evaluation@example.invalid",
           "password": "C0rrect-horse!fictional", "confirm_password": "C0rrect-horse!fictional"}


@pytest.fixture
def client(settings):
    settings.ALLOWED_HOSTS = ["testserver"]
    settings.REGISTRATION_ENABLED = True
    return Client(enforce_csrf_checks=True)


def post(client, data, token=True):
    headers = {}
    if token:
        headers["HTTP_X_CSRFTOKEN"] = client.get("/api/v1/auth/csrf/").json()["csrf_token"]
    return client.post("/api/v1/auth/register/", data, content_type="application/json", **headers)


def test_registration_options_csrf_and_success(client):
    assert client.get("/api/v1/auth/options/").json() == {"registration": True}
    with patch("apps.users.views.reserve_registration") as reserve, patch("apps.users.views.register_user") as register:
        assert post(client, PAYLOAD, False).status_code == 403
        reserve.assert_not_called()
        response = post(client, PAYLOAD)
        assert response.status_code == 201
        assert response.json() == {"created": True}
        assert "sessionid" not in response.cookies
        assert "no-store" in response["Cache-Control"]
        register.assert_called_once_with(name=PAYLOAD["name"], email=PAYLOAD["email"], password=PAYLOAD["password"])


@pytest.mark.parametrize("change", [
    {"is_staff": True}, {"is_superuser": True}, {"id": str(uuid4())},
    {"confirm_password": "Different-password!"}, {"password": "short"},
    {"email": "invalid"}, {"name": "   "},
    {"password": "123456789012", "confirm_password": "123456789012"},
])
def test_invalid_registration_has_no_user_write(client, change):
    with patch("apps.users.views.reserve_registration") as reserve, patch("apps.users.views.register_user") as register:
        assert post(client, {**PAYLOAD, **change}).status_code == 400
        reserve.assert_called_once()
        register.assert_not_called()


def test_disabled_and_throttled(client, settings):
    settings.REGISTRATION_ENABLED = False
    assert client.get("/api/v1/auth/options/").json() == {"registration": False}
    assert post(client, PAYLOAD).status_code == 404
    settings.REGISTRATION_ENABLED = True
    with patch("apps.users.views.reserve_registration", side_effect=Throttled(wait=300)), patch("apps.users.views.register_user") as register:
        response = post(client, PAYLOAD)
        assert response.status_code == 429 and response["Retry-After"] == "300"
        register.assert_not_called()


def test_registration_conflict(client):
    with patch("apps.users.views.reserve_registration"), patch("apps.users.views.register_user", side_effect=ApiError(409, "registration_conflict", "Conflicto")):
        assert post(client, PAYLOAD).status_code == 409


def test_parameterized_creation_hash_and_normalization():
    cursor = MagicMock()
    identifier = uuid4()
    cursor.fetchone.return_value = (identifier,)
    with patch("apps.users.registration.transaction.atomic"), patch("apps.users.registration.connection") as connection, patch("apps.users.registration.initialize_categories") as initialize:
        connection.cursor.return_value.__enter__.return_value = cursor
        result = register_user(name="Evaluador", email="Eval@Example.invalid", password=PAYLOAD["password"])
    initialize.assert_called_once_with(identifier)
    assert result == identifier
    statement, params = cursor.execute.call_args.args
    assert statement.count("%s") == 4 and params[1] == "eval@example.invalid"
    assert params[3].startswith("argon2$argon2id$") and check_password(PAYLOAD["password"], params[3])

@pytest.mark.parametrize("change,field,code", [
    ({"confirm_password": "Different-password!"}, "confirm_password", "password_mismatch"),
    ({"password": "short"}, "password", "min_length"),
    ({"email": "invalid"}, "email", "invalid"),
    ({"password": "123456789012", "confirm_password": "123456789012"}, "password", "password_entirely_numeric"),
    ({"password": "password1234", "confirm_password": "password1234"}, "password", "password_too_common"),
    ({"name": "Similarfictional", "password": "Similarfictional", "confirm_password": "Similarfictional"}, "password", "password_too_similar"),
])
def test_registration_validation_codes(client, change, field, code):
    with patch("apps.users.views.reserve_registration"), patch("apps.users.views.register_user") as register:
        response = post(client, {**PAYLOAD, **change})
        assert response.status_code == 400
        assert code in response.json()["error"]["fields"][field]
        register.assert_not_called()
        assert "password" not in response.cookies
