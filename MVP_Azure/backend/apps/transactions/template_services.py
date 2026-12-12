from django.db import IntegrityError, transaction

from apps.accounts.models import Account, AuditEvent
from apps.categories.services import lock_category
from config.api import ApiError, owned_or_404
from .models import MovementTemplate


def check_references(owner, kind, category_id, account_id):
    # Keep account -> root -> child lock order shared with movement writes.
    if account_id is not None:
        account = owned_or_404(Account.objects.select_for_update(), owner, account_id)
        if not account.active:
            raise ApiError(409, "archived", "La cuenta no esta disponible.")
    category = lock_category(owner, category_id)
    if category.type != kind:
        raise ApiError(400, "incompatible_category", "La categoria no corresponde al tipo.")
    if not category.effective_active:
        raise ApiError(409, "archived", "La categoria no esta disponible.")


def audit(owner, item, action):
    # Do not duplicate the private description in the audit trail.
    AuditEvent.objects.create(actor=owner, resource="mtempl", object_id=item.id,
                              action=action, changes={"revision": item.revision})


def duplicate(error):
    if getattr(getattr(error.__cause__, "diag", None), "constraint_name", None) == "mtempl_owner_name_unique":
        raise ApiError(409, "duplicate_template", "Ya existe una plantilla con ese nombre.") from None


def create_template(owner, *, name, type, category_id, description, account_id=None):
    try:
        with transaction.atomic():
            check_references(owner, type, category_id, account_id)
            item = MovementTemplate.objects.create(owner=owner, name=name, type=type,
                category_id=category_id, account_id=account_id, description=description)
            audit(owner, item, "create")
            return item
    except IntegrityError as error:
        duplicate(error)
        raise


def change_template(owner, identifier, *, revision, **change):
    try:
        with transaction.atomic():
            item = owned_or_404(MovementTemplate.objects.select_for_update(), owner, identifier)
            if item.revision != revision:
                raise ApiError(409, "stale_revision", "Consulta la revision vigente.")
            if not item.active:
                raise ApiError(409, "archived", "La plantilla esta archivada.")
            if "active" not in change:
                check_references(owner, change.get("type", item.type),
                    change.get("category_id", item.category_id), change.get("account_id", item.account_id))
            fields = [field for field, value in change.items() if getattr(item, field) != value]
            if not fields:
                return item
            for field in fields:
                setattr(item, field, change[field])
            item.revision += 1
            item.save(update_fields=[*fields, "revision"])
            audit(owner, item, "archive" if "active" in fields else "edit")
            return item
    except IntegrityError as error:
        duplicate(error)
        raise
