from uuid import uuid4

from django.conf import settings
from django.db import models

from config.money import MAX_MONEY


class AccountType(models.TextChoices):
    CASH = "cash", "Efectivo"
    BANK = "bank", "Banco"
    WALLET = "wallet", "Billetera"


class Account(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    name = models.CharField(max_length=120)
    type = models.CharField(max_length=6, choices=AccountType.choices)
    currency = models.CharField(max_length=3, default="COP")
    opening_balance = models.DecimalField(max_digits=18, decimal_places=2)
    opening_date = models.DateField()
    active = models.BooleanField(default=True)
    revision = models.PositiveIntegerField(default=1)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("owner", "id"), name="account_owner_id_unique"),
            models.CheckConstraint(condition=~models.Q(name=""), name="account_name_present"),
            models.CheckConstraint(condition=models.Q(type__in=AccountType.values), name="account_type_valid"),
            models.CheckConstraint(condition=models.Q(currency="COP"), name="account_currency_cop"),
            models.CheckConstraint(
                condition=models.Q(opening_balance__gte=0, opening_balance__lte=MAX_MONEY),
                name="account_opening_balance_valid",
            ),
            models.CheckConstraint(condition=models.Q(revision__gte=1), name="account_revision_positive"),
        ]


class AuditEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    resource = models.CharField(max_length=8)
    object_id = models.UUIDField()
    action = models.CharField(max_length=7)
    changes = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=("actor", "resource", "object_id", "-created_at"),
                                name="catalog_audit_history_idx")]
