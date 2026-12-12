from django.utils import timezone
from rest_framework.exceptions import ValidationError

from .models import Account


def create_account(owner, *, name, type, currency, opening_balance, opening_date):
    if opening_date > timezone.localdate():
        raise ValidationError({"opening_date": ["La fecha de apertura no puede ser futura."]}, code="future_date")
    return Account.objects.create(
        owner=owner,
        name=name,
        type=type,
        currency=currency,
        opening_balance=opening_balance,
        opening_date=opening_date,
    )
