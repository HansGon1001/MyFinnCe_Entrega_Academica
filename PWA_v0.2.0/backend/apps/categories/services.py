from django.db import IntegrityError, transaction

from apps.accounts.catalog import check_catalog_integrity, record_change

from .models import Category, MovementType


def create_initial_categories(owner):
    Category.objects.bulk_create([
        Category(owner=owner, name="Salario", type=MovementType.INCOME),
        Category(owner=owner, name="Alimentación", type=MovementType.EXPENSE),
    ])


def create_category(owner, *, name, type):
    try:
        with transaction.atomic():
            category = Category.objects.create(owner=owner, name=name, type=type)
            record_change(owner, category, "create", {"name": name, "type": type, "revision": category.revision})
            return category
    except IntegrityError as error:
        check_catalog_integrity(error)
        raise
