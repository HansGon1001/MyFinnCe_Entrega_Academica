from unittest.mock import patch
from uuid import uuid4

import pytest

from apps.accounts.models import Account
from apps.categories.models import Category
from apps.transactions.models import MovementTemplate
from apps.transactions.template_serializers import TemplateInput, TemplateChange, TemplateSerializer
from apps.transactions.template_services import change_template, create_template, check_references
from config.api import ApiError


def payload():
    return {"name":"Campus","type":"expense","category_id":str(uuid4()),"account_id":None,"description":"Viaje"}


@pytest.mark.parametrize("extra", [{"owner_id":"x"},{"amount":"1"},{"effective_date":"2026-12-10"},{"recurrence":"monthly"},{"active":True}])
def test_reject_non_template_fields(extra):
    assert not TemplateInput(data={**payload(),**extra}).is_valid()


def test_create_accepts_optional_account_and_trimmed_name():
    data=payload()
    data.pop("account_id")
    data["name"]=" Campus "
    serializer=TemplateInput(data=data)
    assert serializer.is_valid(), serializer.errors
    assert serializer.validated_data["account_id"] is None
    assert serializer.validated_data["name"]=="Campus"


@pytest.mark.parametrize("data",[{"revision":True,"name":"X"},{"revision":1},{"revision":1,"active":True},{"revision":1,"active":False,"name":"X"},{"revision":1,"amount":"1"}])
def test_change_rejects_invalid_actions(data):
    assert not TemplateChange(data=data).is_valid()


def test_template_availability_derives_from_references():
    root=Category(name="Transporte",type="expense",active=False)
    child=Category(name="Combustible",type="expense",parent=root)
    item=MovementTemplate(name="Campus",type="expense",category=child,description="Viaje")
    assert TemplateSerializer(item).data["available"] is False
    root.active=True
    assert TemplateSerializer(item).data["available"] is True
    item.account=Account(name="Caja",active=False)
    assert TemplateSerializer(item).data["available"] is False


def test_stale_revision_and_archived_block_changes():
    item=MovementTemplate(name="Campus",type="expense",category_id=uuid4(),description="Viaje",revision=2)
    with patch("apps.transactions.template_services.transaction.atomic"),patch("apps.transactions.template_services.owned_or_404",return_value=item),patch.object(item,"save") as save:
        with pytest.raises(ApiError) as e:
            change_template(object(),item.id,revision=1,name="X")
        assert e.value.detail.code=="stale_revision"
        item.active=False
        with pytest.raises(ApiError):
            change_template(object(),item.id,revision=2,name="X")
        save.assert_not_called()


def test_create_checks_references_before_write():
    data=payload()
    with patch("apps.transactions.template_services.transaction.atomic"),patch("apps.transactions.template_services.check_references",side_effect=ApiError(409,"archived","Unavailable")),patch.object(MovementTemplate.objects,"create") as create:
        with pytest.raises(ApiError):
            create_template(object(),**data)
        create.assert_not_called()


def test_reference_type_and_visibility():
    category=Category(name="Fuel",type="expense",active=True)
    with patch("apps.transactions.template_services.lock_category",return_value=category):
        with pytest.raises(ApiError) as e:
            check_references(object(),"income",category.id,None)
        assert e.value.detail.code=="incompatible_category"
        category.active=False
        with pytest.raises(ApiError) as e:
            check_references(object(),"expense",category.id,None)
        assert e.value.detail.code=="archived"
