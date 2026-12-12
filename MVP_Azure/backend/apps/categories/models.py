from uuid import uuid4

from django.conf import settings
from django.db import models
from django.db.models.functions import Lower


class MovementType(models.TextChoices):
    INCOME = "income", "Ingreso"
    EXPENSE = "expense", "Gasto"


class CategoryTemplate(models.Model):
    id = models.UUIDField(primary_key=True, editable=False)
    code = models.CharField(max_length=24, unique=True)
    name = models.CharField(max_length=100)
    type = models.CharField(max_length=7, choices=MovementType.choices)
    parent_template = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT)
    catalog_version = models.PositiveIntegerField(default=1)
    display_order = models.PositiveSmallIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("id", "type"), name="cat_template_id_type_unique"),
            models.CheckConstraint(condition=models.Q(type__in=MovementType.values), name="cat_template_type_valid"),
            models.CheckConstraint(condition=~models.Q(name=""), name="cat_template_name_present"),
            models.CheckConstraint(condition=models.Q(catalog_version__gte=1, display_order__gte=1), name="cat_template_order_valid"),
        ]


class Category(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    name = models.CharField(max_length=100)
    type = models.CharField(max_length=7, choices=MovementType.choices)
    active = models.BooleanField(default=True)
    revision = models.PositiveIntegerField(default=1)
    template = models.ForeignKey(CategoryTemplate, null=True, blank=True, on_delete=models.PROTECT)
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT, related_name="children")

    @property
    def fixed(self):
        return self.template_id is not None

    @property
    def effective_active(self):
        return self.active and (self.parent_id is None or self.parent.active)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("owner", "id", "type"), name="category_owner_id_type_unique"),
            models.UniqueConstraint(fields=("owner", "template"), name="category_owner_template_unique"),
            models.UniqueConstraint("owner", "type", Lower("name"), condition=models.Q(parent__isnull=True, template__isnull=True), name="category_custom_root_unique"),
            models.UniqueConstraint("owner", "type", "parent", Lower("name"), condition=models.Q(parent__isnull=False, template__isnull=True), name="category_custom_child_unique"),
            models.UniqueConstraint("owner", "type", Lower("name"), condition=models.Q(parent__isnull=True, template__isnull=False), name="category_fixed_root_unique"),
            models.UniqueConstraint("owner", "type", "parent", Lower("name"), condition=models.Q(parent__isnull=False, template__isnull=False), name="category_fixed_child_unique"),
            models.CheckConstraint(condition=~models.Q(parent=models.F("id")), name="category_not_self_parent"),
            models.CheckConstraint(condition=~models.Q(name=""), name="category_name_present"),
            models.CheckConstraint(condition=models.Q(type__in=MovementType.values), name="category_type_valid"),
            models.CheckConstraint(condition=models.Q(revision__gte=1), name="category_revision_positive"),
        ]
