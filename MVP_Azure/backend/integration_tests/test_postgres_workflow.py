"""Serial tests for the guarded, preprovisioned TEST database."""

from datetime import timedelta
from decimal import Decimal
from os import environ
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import Client, TestCase
from django.utils import timezone

from apps.accounts.models import Account
from apps.categories.models import Category
from apps.transactions.models import AccountEntry, Transaction
from apps.users.authentication import start_session
from apps.users.management.commands.provision_demo_users import DEMO_USERS


API = "/api/v1/"


class PostgresWorkflowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.a, cls.b = [users.get(email=email) for email, _ in DEMO_USERS]
        cls.income = Category.objects.get(owner=cls.a, type="income", template__code="I01.01", active=True)
        cls.expense = Category.objects.get(owner=cls.a, type="expense", template__code="E01", active=True)

    def setUp(self):
        self.client = self.signed_in(self.a)
        self.today = timezone.localdate()
        self.account_id = self.create_account(self.client, "Caja de prueba")
        self.assertEqual(self.balance(), "0.00")

    def create_account(self, client, name):
        response = self.post(client, "accounts/", {
            "name": name, "type": "cash", "currency": "COP",
            "opening_balance": "0", "opening_date": self.today.isoformat(),
        })
        self.assertEqual(response.status_code, 201)
        return response.json()["id"]

    def signed_in(self, user):
        client = Client(enforce_csrf_checks=True)
        client.force_login(user)
        session = client.session
        start_session(SimpleNamespace(session=session))
        session.save()
        self.assertEqual(client.get(API + "users/me/").json()["id"], str(user.pk))
        return client

    def post(self, client, route, payload, key=None):
        csrf = client.get(API + "auth/csrf/").json()["csrf_token"]
        headers = {"X-CSRFToken": csrf}
        if key is not None:
            headers["Idempotency-Key"] = str(key)
        return client.post(API + route, payload, content_type="application/json", headers=headers)

    def movement(self, kind="income", amount="100000.00", **overrides):
        category = self.income if kind == "income" else self.expense
        return {
            "account_id": self.account_id, "category_id": str(category.pk), "type": kind,
            "amount": amount, "currency": "COP", "effective_date": self.today.isoformat(),
            "description": 'Mov. "ficticio"', **overrides,
        }

    def balance(self, client=None):
        response = (client or self.client).get(f"{API}accounts/{self.account_id}/balance/")
        self.assertEqual(response.status_code, 200)
        return response.json()["balance"]

    def entries(self):
        return AccountEntry.objects.filter(account_id=self.account_id)

    def test_incomes_expenses_replay_reopen_and_owner_isolation(self):
        for kind, category in (("income", self.income), ("expense", self.expense)):
            catalog = self.client.get(API + f"categories/?type={kind}&page_size=100").json()["results"]
            self.assertIn(str(category.pk), {row["id"] for row in catalog})
        key = uuid4()
        created = self.post(self.client, "transactions/", self.movement(), key)
        self.assertEqual(created.status_code, 201)
        replay = self.post(self.client, "transactions/", self.movement(amount="100000", description=' Mov. "ficticio" '), key)
        self.assertEqual(replay.status_code, 200)
        self.assertEqual(replay.json(), created.json())
        conflict = self.post(self.client, "transactions/", self.movement(amount="100001"), key)
        self.assertEqual(conflict.status_code, 409)
        self.assertEqual(conflict.json()["error"]["code"], "idempotency_conflict")
        expense = self.post(self.client, "transactions/", self.movement("expense", "25000"), uuid4())
        self.assertEqual(expense.status_code, 201)
        reopened = self.signed_in(self.a)
        self.assertEqual(self.balance(reopened), "75000.00")
        self.assertCountEqual(self.entries().values_list("delta", flat=True), [Decimal("100000"), Decimal("-25000")])

        other = self.signed_in(self.b)
        self.assertNotIn(self.account_id, {row["id"] for row in other.get(API + "accounts/").json()["results"]})
        routes = [f"accounts/{self.account_id}/", f"accounts/{self.account_id}/balance/", f"categories/{self.income.pk}/"]
        for route in routes:
            self.assertEqual(other.get(API + route).status_code, 404)
        self.assertEqual(self.post(other, "transactions/", self.movement(), key).status_code, 404)
        other_account = self.create_account(other, "Caja de prueba B")
        self.assertEqual(self.post(other, "transactions/", self.movement(account_id=other_account), key).status_code, 404)
        self.assertEqual(self.entries().count(), 2)

    def test_invalid_movements_leave_the_account_unchanged(self):
        invalid = [
            (self.movement(amount="1.001"), 400, "invalid_amount"),
            (self.movement(effective_date=(self.today - timedelta(days=1)).isoformat()), 400, "effective_date_out_of_range"),
            (self.movement(effective_date=(self.today + timedelta(days=1)).isoformat()), 400, "effective_date_out_of_range"),
            (self.movement(category_id=str(self.expense.pk)), 400, "incompatible_category"),
            (self.movement("expense", "0.01"), 409, "insufficient_funds"),
        ]
        for payload, status, code in invalid:
            with self.subTest(code=code):
                response = self.post(self.client, "transactions/", payload, uuid4())
                self.assertEqual(response.status_code, status)
                self.assertEqual(response.json()["error"]["code"], code)
        self.assertEqual(self.balance(), "0.00")
        self.assertFalse(self.entries().exists())

    def test_database_rejects_a_cross_owner_entry(self):
        key = uuid4()
        self.assertEqual(self.post(self.client, "transactions/", self.movement(), key).status_code, 201)
        movement = Transaction.objects.get(owner=self.a, idempotency_key=key)
        other = Account.objects.create(
            owner=self.b, name="Caja B", type="cash", opening_balance=0, opening_date=self.today,
        )
        other_movement = Transaction.objects.create(
            owner=self.a, category=self.income, type="income", amount=1,
            effective_date=self.today, description="Solo prueba de restricción", idempotency_key=uuid4(),
            fingerprint="0" * 64,
        )
        with self.assertRaises(IntegrityError) as caught, transaction.atomic():
            AccountEntry.objects.create(owner=self.a, transaction=other_movement, account=other, delta=1)
        self.assertEqual(caught.exception.__cause__.diag.constraint_name, "entry_account_owner_fk")
        self.assertEqual(movement.entry.account_id, self.entries().get().account_id)

    def test_failed_entry_rolls_back_movement_and_key(self):
        key = uuid4()
        create_entry = AccountEntry.objects.create

        def violate_delta_constraint(**data):
            data["delta"] = Decimal("0.00")
            return create_entry(**data)

        with patch.object(AccountEntry.objects, "create", side_effect=violate_delta_constraint):
            failed = self.post(self.client, "transactions/", self.movement(), key)
        self.assertEqual(failed.status_code, 500)
        self.assertFalse(Transaction.objects.filter(owner=self.a, idempotency_key=key).exists())
        self.assertFalse(self.entries().exists())
        self.assertEqual(self.balance(), "0.00")
        self.assertEqual(self.post(self.client, "transactions/", self.movement(), key).status_code, 201)

    def test_login_using_provisioned_argon2id_password(self):
        password = environ.get("MYFINNCE_DEMO_A_PASSWORD")
        if not password:
            self.skipTest("Requiere la clave ficticia de A inyectada temporalmente en la sesión de TEST.")
        self.assertTrue(self.a.password.startswith("argon2$argon2id$"))
        client = Client(enforce_csrf_checks=True)
        response = self.post(client, "auth/login/", {"email": self.a.email, "password": password})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(client.get(API + "users/me/").json()["id"], str(self.a.id))
        self.assertEqual(self.post(client, "auth/logout/", {}).status_code, 204)
        self.assertEqual(client.get(API + "users/me/").status_code, 401)
