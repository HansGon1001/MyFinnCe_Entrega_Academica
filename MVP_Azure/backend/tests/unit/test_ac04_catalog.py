import csv
import importlib
import json
from decimal import Decimal
from pathlib import Path
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest
from apps.categories.models import Category, CategoryTemplate
from apps.categories.serializers import CategorySerializer, NewCategorySerializer, CategoryChangeSerializer
from apps.categories.services import change_category, create_category
from apps.dashboard.queries import aggregate_roots
from apps.transactions.serializers import MovementFilters
from apps.users.registration import register_user
from config.api import ApiError

ROOT = Path(__file__).resolve().parents[3]


def test_canonical_catalog_matches_frozen_migration_and_client():
    migration = importlib.import_module("apps.categories.migrations.0003_ac04_catalog")
    with (ROOT / "docs/architecture/AC04_CATALOGO_V1.csv").open(encoding="utf-8", newline="") as source:
        rows = list(csv.DictReader(source))
    assert len(rows) == 99 and len({row["code"] for row in rows}) == 99
    assert sum(not row["parent_code"] for row in rows) == 19
    assert tuple((r["code"], r["type"], r["parent_code"] or None, r["name"], int(r["display_order"])) for r in rows) == migration.ROWS
    client = (ROOT / "frontend/src/services/catalog-v1.ts").read_text(encoding="utf-8")
    generated = json.loads(client.split("export const catalogV1 = ", 1)[1].split(" as const;", 1)[0])
    for row in rows:
        row["catalog_version"] = int(row["catalog_version"])
        row["display_order"] = int(row["display_order"])
    assert generated == rows


def test_category_serialization_and_effective_status():
    template = CategoryTemplate(id=uuid4(), code="E04.01", name="Combustible", type="expense", display_order=1)
    root = Category(name="Transporte", type="expense", active=False)
    child = Category(name="Combustible", type="expense", parent=root, template=template)
    data = CategorySerializer(child).data
    assert data["fixed"] is True and data["effective_active"] is False
    assert data["parent_id"] == str(root.id) and data["template_code"] == "E04.01"
    assert CategorySerializer(root).data["parent_id"] is None


@pytest.mark.parametrize("payload", [
    {"name":"X","type":"expense","template_id":str(uuid4())},
    {"name":"X","type":"expense","owner":str(uuid4())},
    {"name":"X","type":"expense","parent_id":"invalid"},
])
def test_custom_create_rejects_forged_fields(payload):
    assert not NewCategorySerializer(data=payload).is_valid()


@pytest.mark.parametrize("payload", [
    {"revision":1,"parent_id":str(uuid4())},
    {"revision":1,"type":"income"},
    {"revision":1,"active":"true"},
    {"revision":True,"active":True},
])
def test_patch_rejects_structure_changes(payload):
    assert not CategoryChangeSerializer(data=payload).is_valid()


def test_patch_accepts_restore_only_for_service_validation():
    assert CategoryChangeSerializer(data={"revision":1,"active":True}).is_valid()
    fixed = Category(name="Transporte", type="expense", template_id=uuid4())
    with patch("apps.categories.services.transaction.atomic"), patch("apps.categories.services.lock_category", return_value=fixed):
        with pytest.raises(ApiError) as error:
            change_category(object(), fixed.id, revision=1, name="Otro")
        assert error.value.detail.code == "fixed_category"


def test_parent_type_and_depth_rejected_without_write():
    root = Category(name="Ingreso",type="income")
    with patch("apps.categories.services.transaction.atomic"), patch("apps.categories.services.lock_category", return_value=root), patch.object(Category.objects,"create") as create:
        with pytest.raises(ApiError):
            create_category(object(), name="Incompatible", type="expense", parent_id=root.id)
        create.assert_not_called()


def test_filter_requires_category_id():
    assert not MovementFilters(data={"category_scope":"subtree"}).is_valid()
    assert MovementFilters(data={"category_id":str(uuid4()),"category_scope":"subtree"}).is_valid()


def test_root_aggregation_does_not_double_count():
    root, child = uuid4(), uuid4()
    rows = [
        {"category_id":root,"category__name":"Transporte","category__template_id":uuid4(),
         "category__parent_id":None,"category__parent__name":None,"category__parent__template_id":None,"type":"expense","amount":Decimal("5000.00")},
        {"category_id":child,"category__name":"Combustible","category__template_id":uuid4(),
         "category__parent_id":root,"category__parent__name":"Transporte","category__parent__template_id":uuid4(),"type":"expense","amount":Decimal("20000.00")},
    ]
    result, = aggregate_roots(rows)
    assert result["amount"] == Decimal("25000.00")
    assert result["direct_amount"] == Decimal("5000.00")
    assert result["children"][0]["amount"] == Decimal("20000.00")


def test_registration_initialization_failure_exits_atomic_with_error():
    cursor = MagicMock()
    cursor.fetchone.return_value = (uuid4(),)
    with patch("apps.users.registration.transaction.atomic") as atomic, patch("apps.users.registration.connection") as connection, patch("apps.users.registration.initialize_categories",side_effect=RuntimeError("fixture")):
        connection.cursor.return_value.__enter__.return_value = cursor
        with pytest.raises(RuntimeError):
            register_user(name="Ficticio",email="fixture@example.invalid",password="Fictional-password123!")
        assert atomic.return_value.__exit__.call_args.args[0] is RuntimeError
