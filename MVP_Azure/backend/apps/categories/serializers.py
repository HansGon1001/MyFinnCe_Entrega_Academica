from rest_framework import serializers
from config.api import CatalogQuery, StrictSerializer, TextField, UUIDField
from .models import MovementType


class CategorySerializer(serializers.Serializer):
    id = UUIDField(read_only=True)
    name = serializers.CharField(read_only=True)
    type = serializers.ChoiceField(choices=MovementType.values, read_only=True)
    active = serializers.BooleanField(read_only=True)
    revision = serializers.IntegerField(read_only=True)
    parent_id = UUIDField(read_only=True, allow_null=True)
    parent_name = serializers.CharField(source="parent.name", read_only=True, allow_null=True)
    template_code = serializers.CharField(source="template.code", read_only=True, allow_null=True)
    display_order = serializers.IntegerField(source="template.display_order", read_only=True, allow_null=True)
    fixed = serializers.BooleanField(read_only=True)
    effective_active = serializers.BooleanField(read_only=True)


class CategoryQuery(CatalogQuery):
    type = serializers.ChoiceField(choices=MovementType.values, required=False)


class NewCategorySerializer(StrictSerializer):
    name = TextField(max_length=100)
    type = serializers.ChoiceField(choices=MovementType.values)
    parent_id = UUIDField(required=False, allow_null=True)


class CategoryChangeSerializer(StrictSerializer):
    revision = serializers.IntegerField(min_value=1, max_value=2147483647)
    name = TextField(max_length=100, required=False)
    active = serializers.BooleanField(required=False)

    def to_internal_value(self, data):
        if isinstance(data, dict):
            if "revision" in data and type(data["revision"]) is not int:
                raise serializers.ValidationError({"revision": ["Usa una revisión entera."]})
            if "active" in data and type(data["active"]) is not bool:
                raise serializers.ValidationError({"active": ["Usa un valor booleano."]})
        return super().to_internal_value(data)

    def validate(self, attrs):
        if ("name" in attrs) == ("active" in attrs):
            raise serializers.ValidationError({"non_field_errors": ["Elige una acción por solicitud."]})
        return attrs
