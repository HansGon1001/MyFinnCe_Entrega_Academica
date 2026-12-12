from rest_framework import serializers

from apps.accounts.serializers import CatalogChangeSerializer
from config.api import CatalogQuery, StrictSerializer, TextField, UUIDField

from .models import MovementType


class CategorySerializer(serializers.Serializer):
    id = UUIDField(read_only=True)
    name = serializers.CharField(read_only=True)
    type = serializers.ChoiceField(choices=MovementType.values, read_only=True)
    active = serializers.BooleanField(read_only=True)
    revision = serializers.IntegerField(read_only=True)


class CategoryQuery(CatalogQuery):
    type = serializers.ChoiceField(choices=MovementType.values, required=False)


class NewCategorySerializer(StrictSerializer):
    name = TextField(max_length=100)
    type = serializers.ChoiceField(choices=MovementType.values)


class CategoryChangeSerializer(CatalogChangeSerializer):
    name = TextField(max_length=100, required=False)
