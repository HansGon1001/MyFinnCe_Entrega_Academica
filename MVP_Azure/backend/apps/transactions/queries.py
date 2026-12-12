from decimal import Decimal

from django.db.models import F, Q, Sum

from apps.accounts.models import Account
from apps.categories.models import Category
from config.api import owned_or_404

from .models import Transaction


HISTORY_ORDER = ("-effective_date", "-created_at", "-id")


def with_balances(accounts):
    return accounts.annotate(balance=F("opening_balance") + Sum(
        "entries__delta", default=Decimal("0.00"), filter=Q(entries__owner_id=F("owner_id")),
    ))


def history(owner):
    return Transaction.objects.filter(owner=owner).select_related("entry__account", "category__parent")


def filtered_movements(owner, filters):
    movements = Transaction.objects.filter(owner=owner)
    account_id = filters.get("account_id")
    category_id = filters.get("category_id")
    if account_id is not None:
        owned_or_404(Account.objects.all(), owner, account_id)
        movements = movements.filter(entry__account_id=account_id)
    if category_id is not None:
        owned_or_404(Category.objects.all(), owner, category_id)
        if filters.get("category_scope") == "subtree":
            movements = movements.filter(Q(category_id=category_id) | Q(category__parent_id=category_id))
        else:
            movements = movements.filter(category_id=category_id)
    for field, lookup in (("type", "type"), ("from", "effective_date__gte"), ("to", "effective_date__lte")):
        if field in filters:
            movements = movements.filter(**{lookup: filters[field]})
    return movements
