from contextlib import nullcontext
from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock
from uuid import uuid4

import pytest
from django.contrib.auth import get_user_model
from django.http import Http404
from django.test import Client
from rest_framework.test import APIRequestFactory, force_authenticate

from apps.accounts.models import Account
from apps.categories.models import Category
from apps.dashboard import queries
from apps.dashboard.serializers import DashboardSerializer
from apps.transactions import queries as history_queries
from apps.transactions.models import Transaction
from apps.transactions.serializers import HistoryQuery, MovementFilters
from apps.transactions.views import MovementDetailView, TransactionsView


@pytest.mark.parametrize("filters", [
    {"from": "2026-12-02", "to": "2026-12-01"},
    {"from": "2026-12-1"}, {"to": "2026-02-29"}, {"type": "transfer"},
    {"category_id": "0"}, {"unrecognized": "x"},
])
def test_dashboard_validates_filters(filters):
    assert not MovementFilters(data=filters).is_valid()


def test_history_accepts_inclusive_filters_and_page():
    day = "2026-12-01"
    query = HistoryQuery(data={"from": day, "to": day, "type": "income", "page": "2"})
    assert query.is_valid(), query.errors
    assert query.validated_data["from"] == query.validated_data["to"] == date.fromisoformat(day)
    assert query.validated_data["page"] == 2
    assert query.validated_data["page_size"] == 25
    assert not MovementFilters(data={"page": "2"}).is_valid()


@pytest.mark.parametrize("lookup", ["account_id", "category_id"])
def test_foreign_reference_is_rejected_before_movement_queries(monkeypatch, lookup):
    owner = object()
    record_id = uuid4()
    target = Account if lookup == "account_id" else Category
    get = Mock(side_effect=target.DoesNotExist)
    monkeypatch.setattr(target.objects, "all", lambda: SimpleNamespace(get=get, model=target))
    monkeypatch.setattr(Transaction.objects, "filter", Mock())
    with pytest.raises(Http404):
        history_queries.filtered_movements(owner, {lookup: record_id})
    get.assert_called_once_with(owner=owner, pk=record_id)


def test_dashboard_uses_exact_totals_and_distinguishes_balance_from_flows(monkeypatch):
    owner = object()
    account_id = uuid4()
    filters = {"account_id": account_id, "from": date(2026, 12, 1)}
    atomic = Mock(return_value=nullcontext())
    cursor = Mock()
    monkeypatch.setattr(queries.transaction, "atomic", atomic)
    monkeypatch.setattr(queries, "connection", SimpleNamespace(cursor=lambda: nullcontext(cursor)))
    movements = MagicMock()
    movements.values.return_value.annotate.return_value.order_by.side_effect = [
        [
            {"effective_date": date(2026, 12, 1), "income": Decimal("100000"), "expense": Decimal("0")},
            {"effective_date": date(2026, 12, 2), "income": Decimal("0"), "expense": Decimal("25000")},
        ],
        [
            {"category_id": uuid4(), "category__name": "Alimentación", "amount": Decimal("25000"),
             "category__template_id": None, "category__parent_id": None,
             "category__parent__name": None, "category__parent__template_id": None, "type": "expense"},
        ],
    ]
    lookup = Mock(return_value=movements)
    monkeypatch.setattr(queries, "filtered_movements", lookup)
    accounts = MagicMock()
    monkeypatch.setattr(Account.objects, "filter", accounts)
    summary = SimpleNamespace(id=account_id, name="Caja", active=False, currency="COP", balance=Decimal("80000"))
    balances = Mock()
    balances.return_value.order_by.return_value = [summary]
    monkeypatch.setattr(queries, "with_balances", balances)

    result = DashboardSerializer(queries.dashboard(owner, filters)).data
    cursor.execute.assert_called_once_with("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
    lookup.assert_called_once_with(owner, filters)
    accounts.assert_called_once_with(owner=owner, currency="COP")
    accounts.return_value.filter.assert_called_once_with(pk=account_id)
    assert (result["balance"], result["income"], result["expense"], result["net"]) == (
        "80000.00", "100000.00", "25000.00", "75000.00",
    )
    assert result["accounts"][0]["active"] is False
    assert result["expenses_by_category"][0]["amount"] == "25000.00"


def test_history_orders_then_paginates_and_preserves_filters(monkeypatch):
    movements = MagicMock()
    selected = movements.select_related.return_value
    selected.order_by.return_value = [object(), object()]
    rendered = Mock(return_value=SimpleNamespace(data=[{"id": "first"}]))
    monkeypatch.setattr("apps.transactions.views.MovementSerializer", rendered)
    monkeypatch.setattr("apps.transactions.views.filtered_movements", lambda owner, filters: movements)
    user = get_user_model()(email="a@example.invalid")
    request = APIRequestFactory().get("/api/v1/transactions/?type=income&page_size=1")
    force_authenticate(request, user=user)
    response = TransactionsView.as_view()(request)
    assert response.data == {
        "count": 2, "next": "/api/v1/transactions/?type=income&page_size=1&page=2",
        "previous": None, "results": [{"id": "first"}],
    }
    rendered.assert_called_once_with(selected.order_by.return_value[:1], many=True)
    selected.order_by.assert_called_once_with("-effective_date", "-created_at", "-id")


@pytest.mark.parametrize("path", ["dashboard/", "transactions/", "transactions/00000000-0000-0000-0000-000000000001/"])
def test_new_read_routes_require_session(path, settings):
    settings.ALLOWED_HOSTS = ["testserver"]
    response = Client().get(f"/api/v1/{path}")
    assert response.status_code == 401
    assert response["Cache-Control"] == "no-store, private"


@pytest.mark.parametrize("method", ["patch", "delete"])
def test_recorded_movements_are_immutable(method):
    request = getattr(APIRequestFactory(), method)("/api/v1/transactions/")
    request.request_id = str(uuid4())
    force_authenticate(request, user=get_user_model()(email="a@example.invalid"))
    assert MovementDetailView.as_view()(request, id=uuid4()).status_code == 405
