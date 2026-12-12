from datetime import timezone

from rest_framework import serializers

from apps.categories.models import MovementType
from config.api import IsoDateField, MoneyField, PageQuery, StrictSerializer, TextField, UUIDField


class MovementFilters(StrictSerializer):
    account_id = UUIDField(required=False)
    category_id = UUIDField(required=False)
    category_scope = serializers.ChoiceField(choices=("exact", "subtree"), required=False)
    type = serializers.ChoiceField(choices=MovementType.values, required=False)
    to = IsoDateField(required=False)

    def get_fields(self):
        return {**super().get_fields(), "from": IsoDateField(required=False)}

    def validate(self, attrs):
        if "category_scope" in attrs and "category_id" not in attrs:
            raise serializers.ValidationError({"category_scope": ["Selecciona una categoría."]})
        if "from" in attrs and "to" in attrs and attrs["from"] > attrs["to"]:
            raise serializers.ValidationError({"to": ["La fecha final debe ser igual o posterior a la inicial."]},
                                              code="invalid_range")
        return attrs


class HistoryQuery(MovementFilters, PageQuery):
    pass


class NewMovementSerializer(StrictSerializer):
    account_id = UUIDField()
    category_id = UUIDField()
    type = serializers.ChoiceField(choices=MovementType.values)
    amount = MoneyField(positive=True)
    currency = serializers.ChoiceField(choices=("COP",))
    effective_date = IsoDateField()
    description = TextField(max_length=500)


class MovementHeaders(StrictSerializer):
    idempotency_key = UUIDField()


class MovementSerializer(NewMovementSerializer):
    id = UUIDField(read_only=True)
    account_id = UUIDField(source="entry.account_id", read_only=True)
    created_at = serializers.DateTimeField(default_timezone=timezone.utc, read_only=True)
    category_name = serializers.CharField(source="category.name", read_only=True)
    category_parent_id = UUIDField(source="category.parent_id", read_only=True, allow_null=True)
    category_parent_name = serializers.CharField(source="category.parent.name", read_only=True, allow_null=True)
    category_fixed = serializers.BooleanField(source="category.fixed", read_only=True)
    category_parent_fixed = serializers.BooleanField(source="category.parent.fixed", read_only=True, allow_null=True)
    account_name = serializers.CharField(source="entry.account.name", read_only=True)


class BalanceSerializer(serializers.Serializer):
    account_id = UUIDField(source="id", read_only=True)
    currency = serializers.CharField(read_only=True)
    balance = MoneyField(read_only=True)
