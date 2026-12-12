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


class DashboardSerializer(serializers.Serializer):
    currency = serializers.CharField()
    balance = MoneyField()
    income = MoneyField()
    expense = MoneyField()
    net = MoneyField()
    accounts = AccountSummarySerializer(many=True)
    by_day = DaySerializer(many=True)
    expenses_by_category = CategoryExpenseSerializer(many=True)
    recent = MovementSerializer(many=True)
