import json
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID

import pytest
from django.urls import Resolver404, resolve

from apps.accounts.models import Account
from apps.categories.models import Category
from apps.transactions.models import AccountEntry, Transaction
from apps.transactions.serializers import BalanceSerializer, MovementHeaders, MovementSerializer, NewMovementSerializer
from apps.transactions.services import movement_fingerprint, register_movement


ACCOUNT = "12345678-1234-1234-1234-123456789abc"
CATEGORY = "12345678-1234-1234-1234-123456789def"
PAYLOAD = {
    "account_id": ACCOUNT, "category_id": CATEGORY, "type": "income", "amount": "100000.00",
    "currency": "COP", "effective_date": "2026-11-01", "description": 'Ingresos "ficticios"',
}


def validated(**changes):
    serializer = NewMovementSerializer(data={**PAYLOAD, **changes})
    assert serializer.is_valid(), serializer.errors
    return serializer.validated_data


@pytest.mark.parametrize("amount", [
    0, 1, 1.0, None, True, "0.00", "01", "1.000", "+1", "1e2", "1,00", " 1", "１", "NaN", "Infinity",
])
def test_movement_rejects_noncanonical_or_nonpositive_money(amount):
    serializer = NewMovementSerializer(data={**PAYLOAD, "amount": amount})
    assert not serializer.is_valid()
    assert "amount" in serializer.errors


def test_idempotency_key_requires_a_uuid_string():
    assert MovementHeaders(data={"idempotency_key": ACCOUNT}).is_valid()
    for key in (None, "", 4, ACCOUNT.replace("-", ""), f"{ACCOUNT}, {CATEGORY}"):
        assert not MovementHeaders(data={"idempotency_key": key}).is_valid()


def test_fingerprint_ties_canonical_values_to_owner_and_intent():
    first = movement_fingerprint(UUID(int=1), **validated())
    assert len(first) == 64
    assert first == movement_fingerprint(UUID(int=1), **validated(
        account_id=ACCOUNT.upper(), amount="100000", description=f' {PAYLOAD["description"]} ',
    ))
    assert first != movement_fingerprint(UUID(int=2), **validated())
    assert first != movement_fingerprint(UUID(int=1), **validated(amount="100000.01"))


def test_matching_replay_returns_before_checking_current_state(monkeypatch):
    owner = SimpleNamespace(pk=UUID(int=1))
    existing = SimpleNamespace(pk=UUID(int=2))
    monkeypatch.setattr("apps.transactions.services.existing_operation", lambda *args: existing)
    assert register_movement(owner, UUID(int=3), **validated()) == (existing, False)


def test_movement_and_balance_serializers_use_uuid_cop_and_utc():
    data = validated()
    account = Account(id=data.pop("account_id"), name="Caja")
    category = Category(id=data.pop("category_id"), name="Salario")
    movement = Transaction(category=category, **data, created_at=datetime(2026, 11, 1, 14, tzinfo=timezone.utc))
    AccountEntry(account=account, transaction=movement, delta=Decimal("100000.00"))
    assert MovementSerializer(movement).data == {
        **PAYLOAD, "id": str(movement.id), "created_at": "2026-11-01T14:00:00Z",
        "account_name": "Caja", "category_name": "Salario",
        "category_parent_id": None, "category_parent_name": None, "category_fixed": False, "category_parent_fixed": None,
    }
    account.balance = Decimal("10000000000000000.00")
    assert BalanceSerializer(account).data == {
        "account_id": ACCOUNT, "currency": "COP", "balance": "10000000000000000.00",
    }


def test_openapi_inventory_matches_routed_methods():
    from config.urls import api_v1

    root = Path(__file__).resolve().parents[3]
    spec = json.loads((root / "docs" / "architecture" / "openapi-v1.json").read_text(encoding="utf-8"))
    server, = spec["servers"]
    assert server["url"] == "/api/v1"
    checked = set()
    for route, methods in spec["paths"].items():
        address = server["url"] + route.replace("{id}", ACCOUNT)
        for method, operation in methods.items():
            if operation["x-status"] == "implemented":
                view = resolve(address).func.view_class
                assert hasattr(view, method)
                checked.add((view, method))
            elif operation["x-status"] == "disabled":
                with pytest.raises(Resolver404):
                    resolve(address)
    assert checked == {
        (pattern.callback.view_class, method)
        for pattern in api_v1
        for method in ("get", "post", "patch", "put", "delete")
        if hasattr(pattern.callback.view_class, method)
    }
