from uuid import uuid4

from django.conf import settings
from django.db import models
from django.db.models.functions import Lower

from apps.categories.models import MovementType
from config.money import MAX_MONEY


class Transaction(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    category = models.ForeignKey("categories.Category", on_delete=models.PROTECT)
    type = models.CharField(max_length=7, choices=MovementType.choices)
    amount = models.DecimalField(max_digits=18, decimal_places=2)
    currency = models.CharField(max_length=3, default="COP")
    effective_date = models.DateField()
    description = models.CharField(max_length=500)
    idempotency_key = models.UUIDField()
    fingerprint = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("owner", "id"), name="movement_owner_id_unique"),
            models.UniqueConstraint(fields=("owner", "idempotency_key"), name="movement_owner_key_unique"),
            models.CheckConstraint(condition=models.Q(type__in=MovementType.values), name="movement_type_valid"),
            models.CheckConstraint(condition=models.Q(currency="COP"), name="movement_currency_cop"),
            models.CheckConstraint(
                condition=models.Q(amount__gt=0, amount__lte=MAX_MONEY), name="movement_amount_valid",
            ),
            models.CheckConstraint(condition=~models.Q(description=""), name="movement_description_present"),
        ]
        indexes = [models.Index(fields=("owner", "-effective_date", "-created_at", "-id"), name="movement_owner_history_idx")]


class AccountEntry(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    transaction = models.OneToOneField(Transaction, on_delete=models.PROTECT, related_name="entry")
    account = models.ForeignKey("accounts.Account", on_delete=models.PROTECT, related_name="entries")
    delta = models.DecimalField(max_digits=18, decimal_places=2)

    class Meta:
        constraints = [models.CheckConstraint(
            condition=models.Q(delta__gte=-MAX_MONEY, delta__lte=MAX_MONEY) & ~models.Q(delta=0),
            name="entry_delta_valid",
        )]

class MovementTemplate(models.Model):
    """Private preset, never a financial transaction or recurring instruction."""
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    name = models.CharField(max_length=100)
    type = models.CharField(max_length=7, choices=MovementType.choices)
    category = models.ForeignKey("categories.Category", on_delete=models.PROTECT)
    account = models.ForeignKey("accounts.Account", null=True, blank=True, on_delete=models.PROTECT)
    description = models.CharField(max_length=500)
    active = models.BooleanField(default=True)
    revision = models.PositiveIntegerField(default=1)

    class Meta:
        constraints = [
            models.UniqueConstraint("owner", Lower("name"), name="mtempl_owner_name_unique"),
            models.CheckConstraint(condition=~models.Q(name=""), name="mtempl_name_present"),
            models.CheckConstraint(condition=~models.Q(description=""), name="mtempl_description_present"),
            models.CheckConstraint(condition=models.Q(type__in=MovementType.values), name="mtempl_type_valid"),
            models.CheckConstraint(condition=models.Q(revision__gte=1), name="mtempl_revision_positive"),
        ]
