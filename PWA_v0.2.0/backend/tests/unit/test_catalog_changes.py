from types import SimpleNamespace
from unittest.mock import MagicMock, Mock
from uuid import uuid4

import pytest
from django.db import IntegrityError

from apps.accounts import catalog
from apps.accounts.models import Account
from apps.accounts.serializers import CatalogChangeSerializer
from apps.categories.serializers import CategoryChangeSerializer, NewCategorySerializer
from config.api import ApiError


@pytest.mark.parametrize("changes", [
    {"revision": "1", "name": "Caja"}, {"revision": True, "active": False},
    {"revision": 1, "active": "false"}, {"revision": 1, "active": True},
    {"revision": 0, "name": "Caja"}, {"revision": 1},
    {"revision": 1, "name": "Caja", "active": False}, {"revision": 1, "type": "cash"},
])
def test_changes_require_one_allowed_action_and_integer_revision(changes):
    assert not CatalogChangeSerializer(data=changes).is_valid()


def test_category_name_limits_and_trimming():
    creation = NewCategorySerializer(data={"name": " Viajes ", "type": "expense"})
    assert creation.is_valid()
    assert creation.validated_data["name"] == "Viajes"
    assert not CategoryChangeSerializer(data={"revision": 1, "name": "a" * 101}).is_valid()


@pytest.fixture
def item_and_atomic(monkeypatch):
    owner = object()
    item = Account(pk=uuid4(), name="Caja")
    item.save = Mock()
    atomic = MagicMock()
    monkeypatch.setattr(catalog.transaction, "atomic", atomic)
    monkeypatch.setattr(Account.objects, "select_for_update", lambda: "locked")
    lookup = Mock(return_value=item)
    monkeypatch.setattr(catalog, "owned_or_404", lookup)
    audit = Mock()
    monkeypatch.setattr(catalog, "record_change", audit)
    return owner, item, atomic, lookup, audit


def test_rename_uses_owner_lock_and_audits_in_the_same_transaction(item_and_atomic):
    owner, item, atomic, lookup, audit = item_and_atomic
    result = catalog.change_catalog_item(Account, owner, item.pk, revision=1, name="Billetes")
    lookup.assert_called_once_with("locked", owner, item.pk)
    item.save.assert_called_once_with(update_fields=["name", "revision"])
    audit.assert_called_once_with(owner, item, "rename", {
        "name": {"before": "Caja", "after": "Billetes"}, "revision": {"before": 1, "after": 2},
    })
    assert result.revision == 2
    atomic.return_value.__exit__.assert_called_once_with(None, None, None)


@pytest.mark.parametrize(("revision", "active", "code"), [(2, True, "stale_revision"), (1, False, "archived")])
def test_conflicts_leave_catalog_and_audit_unchanged(item_and_atomic, revision, active, code):
    owner, item, _, _, audit = item_and_atomic
    item.active = active
    with pytest.raises(ApiError) as error:
        catalog.change_catalog_item(Account, owner, item.pk, revision=revision, active=False)
    assert error.value.detail.code == code
    item.save.assert_not_called()
    audit.assert_not_called()


def test_audit_failure_exits_atomic_block_with_exception(item_and_atomic):
    owner, item, atomic, _, audit = item_and_atomic
    audit.side_effect = IntegrityError("fallo controlado")
    with pytest.raises(IntegrityError):
        catalog.change_catalog_item(Account, owner, item.pk, revision=1, active=False)
    assert atomic.return_value.__exit__.call_args.args[0] is IntegrityError


def test_only_named_uniqueness_constraint_maps_to_duplicate_category():
    error = IntegrityError()
    error.__cause__ = RuntimeError()
    error.__cause__.diag = SimpleNamespace(constraint_name="category_owner_type_name_unique")
    with pytest.raises(ApiError) as failure:
        catalog.check_catalog_integrity(error)
    assert failure.value.status_code == 409
    assert failure.value.detail.code == "duplicate_category"
