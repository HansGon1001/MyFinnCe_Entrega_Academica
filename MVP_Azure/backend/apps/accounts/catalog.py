from django.db import IntegrityError, transaction

from config.api import ApiError, owned_or_404

from .models import AuditEvent


def record_change(actor, resource, action, fields):
    AuditEvent.objects.create(
        actor=actor, resource=resource._meta.model_name, object_id=resource.pk,
        action=action, changes=fields,
    )


def check_catalog_integrity(error):
    constraint = getattr(getattr(error.__cause__, "diag", None), "constraint_name", None)
    if constraint in {"category_owner_type_name_unique", "category_custom_root_unique", "category_custom_child_unique", "category_fixed_root_unique", "category_fixed_child_unique", "category_fixed_name_collision"}:
        raise ApiError(409, "duplicate_category", "Ya existe una categoría con ese nombre y tipo.") from None


def change_catalog_item(model, actor, object_id, *, revision, **change):
    try:
        with transaction.atomic():
            item = owned_or_404(model.objects.select_for_update(), actor, object_id)
            if item.revision != revision:
                raise ApiError(409, "stale_revision", "El registro cambió. Consulta la versión vigente.")
            if not item.active:
                raise ApiError(409, "archived", "El registro está archivado.")
            field, value = next(iter(change.items()))
            previous = getattr(item, field)
            if previous == value:
                return item
            setattr(item, field, value)
            item.revision += 1
            item.save(update_fields=[field, "revision"])
            record_change(actor, item, "rename" if field == "name" else "archive", {
                field: {"before": previous, "after": value},
                "revision": {"before": revision, "after": item.revision},
            })
            return item
    except IntegrityError as error:
        check_catalog_integrity(error)
        raise
