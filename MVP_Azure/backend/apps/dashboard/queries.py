from decimal import Decimal, localcontext

from django.db import connection, transaction
from django.db.models import Q, Sum

from apps.accounts.models import Account
from apps.categories.models import MovementType
from apps.transactions.queries import HISTORY_ORDER, filtered_movements, with_balances


def aggregate_roots(rows):
    roots = {}
    with localcontext() as context:
        context.prec = 64
        for row in rows:
            parent_id = row["category__parent_id"]
            root_id = parent_id or row["category_id"]
            root = roots.setdefault(root_id, {
                "category_id": root_id, "name": row["category__parent__name"] if parent_id else row["category__name"],
                "type": row["type"], "fixed": (row["category__parent__template_id"] if parent_id else row["category__template_id"]) is not None,
                "amount": Decimal("0.00"), "direct_amount": Decimal("0.00"), "children": [],
            })
            root["amount"] += row["amount"]
            if parent_id:
                root["children"].append({"category_id": row["category_id"], "name": row["category__name"],
                                         "fixed": row["category__template_id"] is not None, "amount": row["amount"]})
            else:
                root["direct_amount"] += row["amount"]
    for root in roots.values():
        root["children"].sort(key=lambda child: (child["name"], str(child["category_id"])))
    return sorted(roots.values(), key=lambda root: (root["type"], root["name"], str(root["category_id"])))


def dashboard(owner, filters):
    with transaction.atomic():
        # Take the snapshot before checking references or reading any balances and flows.
        with connection.cursor() as cursor:
            cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")

        movements = filtered_movements(owner, filters)
        accounts = Account.objects.filter(owner=owner, currency="COP")
        if "account_id" in filters:
            accounts = accounts.filter(pk=filters["account_id"])
        accounts = list(with_balances(accounts).order_by("name", "id"))

        by_day = list(movements.values("effective_date").annotate(
            income=Sum("amount", filter=Q(type=MovementType.INCOME), default=Decimal("0.00")),
            expense=Sum("amount", filter=Q(type=MovementType.EXPENSE), default=Decimal("0.00")),
        ).order_by("effective_date"))
        with localcontext() as context:
            context.prec = 64  # NUMERIC(18,2) plus the digits of a PostgreSQL bigint row count.
            income = sum((day["income"] for day in by_day), Decimal("0.00"))
            expense = sum((day["expense"] for day in by_day), Decimal("0.00"))
            balance = sum((account.balance for account in accounts), Decimal("0.00"))
            net = income - expense
        category_rows = list(movements.values(
            "category_id", "category__name", "category__template_id", "category__parent_id",
            "category__parent__name", "category__parent__template_id", "type",
        ).annotate(amount=Sum("amount")).order_by("-amount", "category_id"))
        expenses_by_category = [row for row in category_rows if row["type"] == MovementType.EXPENSE]
        roots = aggregate_roots(category_rows)
        return {
            "currency": "COP",
            "balance": balance,
            "income": income,
            "expense": expense,
            "net": net,
            "accounts": accounts,
            "by_day": by_day,
            "expenses_by_category": expenses_by_category,
            "category_totals_by_root": roots,
            "recent": list(movements.select_related("entry__account", "category__parent").order_by(*HISTORY_ORDER)[:5]),
        }
