from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import Mock

import pytest
from django.test import Client
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.accounts.serializers import AccountSerializer, NewAccountSerializer
from apps.accounts.services import create_account
from apps.categories.serializers import CategoryQuery


ACCOUNT = {
    "name": " Caja ", "type": "cash", "currency": "COP",
    "opening_balance": "0", "opening_date": "2026-11-01",
}


def test_account_serializes_money_and_date_in_the_common_contract(monkeypatch):
    from apps.accounts.models import Account

    monkeypatch.setattr(Account.objects, "create", Account)
    payload = NewAccountSerializer(data=ACCOUNT)
    assert payload.is_valid(), payload.errors
    assert payload.validated_data["opening_balance"] == Decimal("0.00")
    account = create_account(None, **payload.validated_data)
    assert AccountSerializer(account).data == {
        **ACCOUNT, "id": str(account.id), "name": "Caja", "opening_balance": "0.00",
        "active": True, "revision": 1,
    }


@pytest.mark.parametrize(("field", "value"), [
    ("name", 123), ("name", "   "), ("type", "credit"), ("owner", "someone"),
    ("currency", "USD"), ("opening_date", "2026-2-01"), ("opening_date", "20261101"),
    ("opening_date", "2026-11-31"), ("opening_balance", "0.000"), ("opening_balance", 0),
    ("opening_balance", "10000000000000000.00"), ("opening_balance", "−1"),
])
def test_account_rejects_invalid_contract_inputs(field, value):
    assert not NewAccountSerializer(data={**ACCOUNT, field: value}).is_valid()


def test_account_rejects_future_opening_before_creating_a_row(monkeypatch):
    from apps.accounts.models import Account

    create = Mock()
    monkeypatch.setattr(Account.objects, "create", create)
    monkeypatch.setattr("apps.accounts.services.timezone.localdate", lambda: date(2026, 11, 1))
    with pytest.raises(ValidationError):
        create_account(None, **{
            **ACCOUNT, "opening_date": timezone.localdate() + timedelta(days=1),
        })
    create.assert_not_called()


@pytest.mark.parametrize("query", [{"active": "yes"}, {"type": "transfer"}, {"page_size": "101"}, {"page": "1.0"}, {"page": "0"}])
def test_catalog_rejects_invalid_filters(query):
    assert not CategoryQuery(data=query).is_valid()


@pytest.mark.parametrize("path", ["accounts/", "accounts/00000000-0000-0000-0000-000000000001/", "categories/"])
def test_catalog_routes_deny_anonymous_access_without_database(path, settings):
    settings.ALLOWED_HOSTS = ["testserver"]
    response = Client().get(f"/api/v1/{path}")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "not_authenticated"
