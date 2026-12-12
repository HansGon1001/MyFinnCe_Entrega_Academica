import hashlib
import json

from django.db import IntegrityError, transaction
from django.http import Http404
from django.utils import timezone

from apps.accounts.models import Account
from apps.categories.models import MovementType
from apps.categories.services import lock_category

from .models import AccountEntry, Transaction
from .queries import with_balances


class MovementRejected(Exception):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def movement_fingerprint(owner_id, *, account_id, category_id, type, amount, currency, effective_date, description):
    canonical = {
        "route": "/api/v1/transactions/",
        "owner": str(owner_id),
        "account_id": str(account_id),
        "category_id": str(category_id),
        "type": type,
        "amount": format(amount, ".2f"),
        "currency": currency,
        "effective_date": effective_date.isoformat(),
        "description": description,
    }
    payload = json.dumps(canonical, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def existing_operation(owner, key, fingerprint):
    movement = Transaction.objects.select_related("entry__account", "category").filter(
        owner=owner, idempotency_key=key,
    ).first()
    if movement is not None and movement.fingerprint != fingerprint:
        raise MovementRejected("idempotency_conflict")
    return movement


def register_movement(owner, key, *, account_id, category_id, type, amount, currency, effective_date, description):
    fingerprint = movement_fingerprint(
        owner.pk, account_id=account_id, category_id=category_id, type=type, amount=amount,
        currency=currency, effective_date=effective_date, description=description,
    )
    repeat = existing_operation(owner, key, fingerprint)
    if repeat is not None:
        return repeat, False

    try:
        with transaction.atomic():
            # All writers must acquire locks in account, category root, child order.
            accounts = Account.objects.filter(owner=owner, pk=account_id)
            account = accounts.select_for_update().first()
            category = None
            if account is not None:
                try:
                    category = lock_category(owner, category_id)
                except Http404:
                    pass

            repeat = existing_operation(owner, key, fingerprint)
            if repeat is not None:
                return repeat, False
            if account is None or category is None:
                raise MovementRejected("not_found")
            if not account.active or not category.effective_active:
                raise MovementRejected("archived")
            if category.type != type:
                raise MovementRejected("incompatible_category")
            if not account.opening_date <= effective_date <= timezone.localdate():
                raise MovementRejected("effective_date_out_of_range")

            delta = amount
            if type == MovementType.EXPENSE:
                balance = with_balances(accounts).values_list("balance", flat=True).get()
                if amount > balance:
                    raise MovementRejected("insufficient_funds")
                delta = -amount

            movement = Transaction.objects.create(
                owner=owner, category=category, type=type, amount=amount, currency=currency,
                effective_date=effective_date, description=description,
                idempotency_key=key, fingerprint=fingerprint,
            )
            AccountEntry.objects.create(owner=owner, transaction=movement, account=account, delta=delta)
            return movement, True
    except IntegrityError as error:
        constraint = getattr(getattr(error.__cause__, "diag", None), "constraint_name", None)
        if constraint != "movement_owner_key_unique":
            raise
        # The losing insert is rolled back. READ COMMITTED can now read the winner.
        repeat = existing_operation(owner, key, fingerprint)
        if repeat is None:
            raise
        return repeat, False
