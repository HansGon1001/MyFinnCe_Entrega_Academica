from unittest.mock import AsyncMock, Mock
from uuid import UUID

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db.models import UniqueConstraint
from django.db.models.functions import Lower

from apps.users.models import User


EMAIL = "titular.a@example.invalid"
NAME = "Titular A"
PASSWORD = "credencial-ficticia-A"


@pytest.fixture
def save_user(monkeypatch):
    save = Mock()
    monkeypatch.setattr(User, "save", save)
    return save


def test_configured_user_uses_email_identity_and_uuid_primary_key():
    user = User(email=EMAIL, name=NAME)

    assert get_user_model() is User
    assert isinstance(user, AbstractUser)
    assert user.USERNAME_FIELD == "email"
    assert user.REQUIRED_FIELDS == ["name"]
    assert isinstance(user.pk, UUID)
    assert user.pk != User().pk
    assert not User._meta.pk.editable
    assert "username" not in {field.name for field in User._meta.get_fields()}
    assert user.get_full_name() == user.get_short_name() == NAME


def test_model_declares_case_insensitive_email_uniqueness():
    assert User._meta.get_field("email").unique
    assert User._meta.constraints == [
        UniqueConstraint(Lower("email"), name="users_user_email_lower_unique"),
    ]


def test_create_user_normalizes_fields_and_hashes_password(save_user):
    user = User.objects.db_manager("test-alias").create_user(
        "  Titular.A@EXAMPLE.INVALID ", f"  {NAME}  ", PASSWORD,
    )

    assert user.email == EMAIL and user.name == NAME
    assert user.is_active and not user.is_staff and not user.is_superuser
    assert user.password.startswith("argon2$argon2id$")
    assert PASSWORD not in user.password
    assert user.check_password(PASSWORD)
    assert not user.check_password("credencial-ficticia-distinta")
    save_user.assert_called_once_with(using="test-alias")


def test_create_user_without_password_creates_an_unusable_password(save_user):
    user = User.objects.create_user(EMAIL, NAME, is_active=False)

    assert not user.is_active
    assert not user.has_usable_password()
    assert not user.check_password(PASSWORD)
    save_user.assert_called_once_with(using=None)


@pytest.mark.parametrize(
    ("email", "name", "password", "field"),
    [
        ("  ", NAME, PASSWORD, "email"),
        ("correo-invalido", NAME, PASSWORD, "email"),
        (EMAIL, "  ", PASSWORD, "name"),
        (EMAIL, "A" * 151, PASSWORD, "name"),
        (EMAIL, NAME, "", "password"),
    ],
)
def test_create_user_rejects_invalid_fields_before_saving(save_user, email, name, password, field):
    with pytest.raises(ValidationError) as error:
        User.objects.create_user(email, name, password)

    assert field in error.value.message_dict
    save_user.assert_not_called()


def test_create_superuser_sets_admin_flags_and_hashes_password(save_user):
    user = User.objects.create_superuser(EMAIL, NAME, PASSWORD)

    assert user.is_active and user.is_staff and user.is_superuser
    assert user.password.startswith("argon2$argon2id$")
    save_user.assert_called_once_with(using=None)


@pytest.mark.parametrize("flag", ["is_staff", "is_superuser"])
def test_create_superuser_rejects_disabled_admin_flags(save_user, flag):
    with pytest.raises(ValueError, match=flag):
        User.objects.create_superuser(EMAIL, NAME, PASSWORD, **{flag: False})

    save_user.assert_not_called()


@pytest.mark.parametrize("password", [None, ""])
def test_create_superuser_requires_password(save_user, password):
    with pytest.raises(ValidationError) as error:
        User.objects.create_superuser(EMAIL, NAME, password)

    assert "password" in error.value.message_dict
    save_user.assert_not_called()


def test_identity_lookup_uses_normalized_email_synchronously_and_asynchronously(monkeypatch):
    manager = User.objects
    user = User(email=EMAIL, name=NAME)
    queryset = Mock(get=Mock(return_value=user), aget=AsyncMock(return_value=user))
    alias = Mock(return_value=queryset)
    monkeypatch.setattr(manager, "alias", alias)

    assert manager.get_by_natural_key("  Titular.A@Example.Invalid  ") is user
    # AsyncMock completes immediately, so the test needs no event-loop sockets.
    lookup = manager.aget_by_natural_key("TITULAR.A@EXAMPLE.INVALID")
    with pytest.raises(StopIteration) as result:
        lookup.send(None)
    assert result.value.value is user
    assert alias.call_count == 2
    assert alias.call_args.kwargs["email_lower"] == Lower("email")
    queryset.get.assert_called_once_with(email_lower=EMAIL)
    queryset.aget.assert_awaited_once_with(email_lower=EMAIL)
