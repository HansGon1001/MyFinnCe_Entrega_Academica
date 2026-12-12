from rest_framework import serializers

from apps.categories.models import MovementType
from config.api import StrictSerializer, TextField, UUIDField


class TemplateInput(StrictSerializer):
    name = TextField(max_length=100)
    type = serializers.ChoiceField(choices=MovementType.values)
    category_id = UUIDField()
    account_id = UUIDField(allow_null=True, required=False, default=None)
    description = TextField(max_length=500)


class TemplateChange(StrictSerializer):
    revision = serializers.IntegerField(min_value=1, max_value=2147483647)
    name = TextField(max_length=100, required=False)
    type = serializers.ChoiceField(choices=MovementType.values, required=False)
    category_id = UUIDField(required=False)
    account_id = UUIDField(allow_null=True, required=False)
    description = TextField(max_length=500, required=False)
    active = serializers.BooleanField(required=False)

    def to_internal_value(self, data):
        if isinstance(data, dict):
            if "revision" in data and type(data["revision"]) is not int:
                raise serializers.ValidationError({"revision": ["Usa una revision entera."]})
            if "active" in data and data["active"] is not False:
                raise serializers.ValidationError({"active": ["Solo se permite archivar."]})
        return super().to_internal_value(data)

    def validate(self, attrs):
        if len(attrs) < 2 or ("active" in attrs and len(attrs) != 2):
            raise serializers.ValidationError({"non_field_errors": ["Elige editar o archivar."]})
        return attrs


class TemplateSerializer(serializers.Serializer):
    id = UUIDField(read_only=True)
    name = serializers.CharField(read_only=True)
    type = serializers.ChoiceField(choices=MovementType.values, read_only=True)
    category_id = UUIDField(read_only=True)
    account_id = UUIDField(read_only=True, allow_null=True)
    description = serializers.CharField(read_only=True)
    active = serializers.BooleanField(read_only=True)
    revision = serializers.IntegerField(read_only=True)
    available = serializers.SerializerMethodField()

    def get_available(self, item):
        return bool(item.active and item.category.effective_active
                    and (item.account_id is None or item.account.active))
