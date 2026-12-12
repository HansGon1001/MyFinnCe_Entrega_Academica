from django.db import IntegrityError, transaction
from django.db.models.functions import Lower

from apps.accounts.catalog import check_catalog_integrity, record_change
from config.api import ApiError, owned_or_404
from .models import Category, CategoryTemplate


def initialize_categories(owner_id):
    """Called in the same transaction as user creation; never on GET."""
    templates = list(CategoryTemplate.objects.order_by("display_order", "code"))
    if len(templates) != 99 or sum(t.parent_template_id is None for t in templates) != 19:
        raise RuntimeError("AC04 catalog version incomplete")
    existing = {c.template_id: c for c in Category.objects.filter(owner_id=owner_id, template__isnull=False)}
    for level in (False, True):
        for template in templates:
            if bool(template.parent_template_id) != level:
                continue
            parent_id = existing[template.parent_template_id].id if level else None
            if template.id not in existing:
                category, _ = Category.objects.get_or_create(
                    owner_id=owner_id, template_id=template.id,
                    defaults={"name": template.name, "type": template.type, "parent_id": parent_id},
                )
                existing[template.id] = category
            category = existing[template.id]
            if (category.name, category.type, category.parent_id) != (template.name, template.type, parent_id):
                raise RuntimeError("AC04 category materialization mismatch")


def create_initial_categories(owner):
    initialize_categories(owner.pk)


def lock_category(owner, identifier):
    """Root then child; all movement/catalog writers share this ordering."""
    item = owned_or_404(Category.objects.all(), owner, identifier)
    if item.parent_id is not None:
        parent = owned_or_404(Category.objects.select_for_update(), owner, item.parent_id)
        item = owned_or_404(Category.objects.select_for_update(), owner, identifier)
        item.parent = parent
    else:
        item = owned_or_404(Category.objects.select_for_update(), owner, identifier)
    return item


def reject_fixed_collision(owner, name, kind, parent_id):
    # DB trigger is the final guard; use PostgreSQL Lower on both operands.
    from django.db.models import Value
    if Category.objects.filter(owner=owner, type=kind, parent_id=parent_id, template__isnull=False).annotate(
        normalized_name=Lower("name")
    ).filter(normalized_name=Lower(Value(name))).exists():
        raise ApiError(409, "duplicate_category", "Ya existe una categoría predefinida con ese nombre.")


def create_category(owner, *, name, type, parent_id=None):
    try:
        with transaction.atomic():
            if parent_id is not None:
                parent = lock_category(owner, parent_id)
                if parent.parent_id is not None or parent.type != type:
                    raise ApiError(400, "incompatible_category", "Selecciona una categoría principal del mismo tipo.")
                if not parent.effective_active:
                    raise ApiError(409, "archived", "La categoría principal no está disponible.")
            reject_fixed_collision(owner, name, type, parent_id)
            category = Category.objects.create(owner=owner, name=name, type=type, parent_id=parent_id)
            record_change(owner, category, "create", {"name": name, "type": type, "revision": category.revision,
                                                       "parent_id": str(parent_id) if parent_id else None})
            return category
    except IntegrityError as error:
        check_catalog_integrity(error)
        raise


def change_category(owner, identifier, *, revision, **change):
    try:
        with transaction.atomic():
            item = lock_category(owner, identifier)
            if item.revision != revision:
                raise ApiError(409, "stale_revision", "El registro cambió. Consulta la versión vigente.")
            field, value = next(iter(change.items()))
            if item.fixed and field == "name":
                raise ApiError(409, "fixed_category", "Las categorías predefinidas no se pueden renombrar.")
            if not item.fixed and (not item.active or (field == "active" and value)):
                raise ApiError(409, "archived", "El registro está archivado o no admite reactivación.")
            previous = getattr(item, field)
            if previous == value:
                return item
            if field == "name":
                reject_fixed_collision(owner, value, item.type, item.parent_id)
            setattr(item, field, value)
            item.revision += 1
            item.save(update_fields=[field, "revision"])
            action = "rename" if field == "name" else ("show" if value else "hide") if item.fixed else "archive"
            record_change(owner, item, action, {field: {"before": previous, "after": value},
                                                "revision": {"before": revision, "after": item.revision}})
            return item
    except IntegrityError as error:
        check_catalog_integrity(error)
        raise
