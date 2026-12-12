from uuid import uuid4

from django.conf import settings
from django.db import models
from django.db.models.functions import Lower


class MovementType(models.TextChoices):
    INCOME = "income", "Ingreso"
    EXPENSE = "expense", "Gasto"


class Category(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    name = models.CharField(max_length=100)
    type = models.CharField(max_length=7, choices=MovementType.choices)
    active = models.BooleanField(default=True)
    revision = models.PositiveIntegerField(default=1)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("owner", "id", "type"), name="category_owner_id_type_unique"),
            models.UniqueConstraint("owner", "type", Lower("name"), name="category_owner_type_name_unique"),
            models.CheckConstraint(condition=~models.Q(name=""), name="category_name_present"),
            models.CheckConstraint(condition=models.Q(type__in=MovementType.values), name="category_type_valid"),
            models.CheckConstraint(condition=models.Q(revision__gte=1), name="category_revision_positive"),
        ]
