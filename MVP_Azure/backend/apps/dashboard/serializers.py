from rest_framework import serializers

from apps.transactions.serializers import BalanceSerializer, MovementSerializer
from config.api import MoneyField


class AccountSummarySerializer(BalanceSerializer):
    name = serializers.CharField()
    active = serializers.BooleanField()


class DaySerializer(serializers.Serializer):
    date = serializers.DateField(source="effective_date")
    income = MoneyField()
    expense = MoneyField()


class CategoryExpenseSerializer(serializers.Serializer):
    category_id = serializers.UUIDField()
    name = serializers.CharField(source="category__name")
    amount = MoneyField()


class CategoryChildSerializer(serializers.Serializer):
    category_id = serializers.UUIDField()
    name = serializers.CharField()
    fixed = serializers.BooleanField()
    amount = MoneyField()


class CategoryRootSerializer(CategoryChildSerializer):
    type = serializers.CharField()
    direct_amount = MoneyField()
    children = CategoryChildSerializer(many=True)


class DashboardSerializer(serializers.Serializer):
    currency = serializers.CharField()
    balance = MoneyField()
    income = MoneyField()
    expense = MoneyField()
    net = MoneyField()
    accounts = AccountSummarySerializer(many=True)
    by_day = DaySerializer(many=True)
    expenses_by_category = CategoryExpenseSerializer(many=True)
    category_totals_by_root = CategoryRootSerializer(many=True)
    recent = MovementSerializer(many=True)
