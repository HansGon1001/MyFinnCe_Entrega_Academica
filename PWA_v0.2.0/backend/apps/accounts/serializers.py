from rest_framework import serializers

from config.api import IsoDateField, MoneyField, StrictSerializer, TextField, UUIDField

from .models import AccountType


class NewAccountSerializer(StrictSerializer):
    name = TextField(max_length=120)
    type = serializers.ChoiceField(choices=AccountType.values)
    currency = serializers.ChoiceField(choices=("COP",))
    opening_balance = MoneyField()
    opening_date = IsoDateField()


class AccountSerializer(NewAccountSerializer):
    id = UUIDField(read_only=True)
    active = serializers.BooleanField(read_only=True)
    revision = serializers.IntegerField(read_only=True)


class CatalogChangeSerializer(StrictSerializer):
    revision = serializers.IntegerField(min_value=1, max_value=2147483647)
    name = TextField(max_length=120, required=False)
    active = serializers.BooleanField(required=False)

    def to_internal_value(self, data):
        if isinstance(data, dict):
            if "revision" in data and type(data["revision"]) is not int:
                raise serializers.ValidationError({"revision": ["Usa una revisión entera."]})
            if "active" in data and data["active"] is not False:
                raise serializers.ValidationError({"active": ["Solo se admite archivar."]})
        return super().to_internal_value(data)

    def validate(self, attrs):
        if ("name" in attrs) == ("active" in attrs):
            raise serializers.ValidationError({"non_field_errors": ["Elige una acción por solicitud."]})
        return attrs
