"""AC-03: real PostgreSQL TEST, serial TestCase rollback, no DEV writes."""
from uuid import uuid4
from secrets import token_urlsafe

from django.contrib.auth import get_user_model
from django.db import connection, DatabaseError, transaction
from django.test import Client, TestCase, override_settings

API = "/api/v1/"


@override_settings(REGISTRATION_ENABLED=True, LOGIN_RATE_LIMIT_ENABLED=True)
class RegistrationIntegrationTests(TestCase):
    def post(self, client, route, data, key=None):
        token = client.get(API + "auth/csrf/").json()["csrf_token"]
        headers = {"HTTP_X_CSRFTOKEN": token, "REMOTE_ADDR": "192.0.2.217"}
        if key is not None:
            headers["HTTP_IDEMPOTENCY_KEY"] = str(key)
        return client.post(API + route, data, content_type="application/json", **headers)

    def test_create_login_isolate_and_limit(self):
        client = Client(enforce_csrf_checks=True)
        email = "ac03-" + uuid4().hex + "@example.invalid"
        password = token_urlsafe(24)
        data = {"name": "Evaluador ficticio AC03", "email": email, "password": password, "confirm_password": password}
        assert self.post(client, "auth/register/", {**data, "is_superuser": True}).status_code == 400
        assert self.post(client, "auth/register/", data).status_code == 201
        user = get_user_model().objects.get(email=email)
        assert user.is_active and not user.is_staff and not user.is_superuser
        assert user.password.startswith("argon2$argon2id$") and user.check_password(password)
        assert self.post(client, "auth/register/", {**data, "email": email.upper()}).status_code == 409
        assert self.post(client, "auth/register/", {**data, "confirm_password": "mismatch-password"}).status_code == 400
        assert self.post(client, "auth/register/", data).status_code == 409
        limited = self.post(client, "auth/register/", data)
        assert limited.status_code == 429 and int(limited["Retry-After"]) > 0
        assert self.post(client, "auth/login/", {"email": email, "password": password}).status_code == 200
        assert client.get(API + "users/me/").json()["id"] == str(user.pk)
        assert client.get(API + "accounts/").json()["count"] == 0
        assert client.get(API + "categories/").json()["count"] == 99
        # The dashboard opens its own REPEATABLE READ READ ONLY transaction,
        # which cannot be nested in the rollback-only TestCase transaction.
        # Verify the actual financial ledger instead; dashboard remains a
        # connected acceptance check outside the rollback suite.
        assert client.get(API + "transactions/").json()["count"] == 0
        from django.utils import timezone
        today = timezone.localdate().isoformat()
        account = self.post(client, "accounts/", {
            "name": "Caja AC03", "type": "cash", "currency": "COP",
            "opening_balance": "0.00", "opening_date": today,
        })
        self.assertEqual(account.status_code, 201)
        account_id = account.json()["id"]
        for kind, name, amount in (("income", "Salario AC03", "100000.00"), ("expense", "Comida AC03", "25000.00")):
            category = self.post(client, "categories/", {"name": name, "type": kind})
            self.assertEqual(category.status_code, 201)
            movement = self.post(client, "transactions/", {
                "account_id": account_id, "category_id": category.json()["id"],
                "type": kind, "amount": amount, "currency": "COP",
                "effective_date": today, "description": name,
            }, key=uuid4())
            self.assertEqual(movement.status_code, 201)
        assert self.post(client, "auth/logout/", {}).status_code == 204
        assert self.post(client, "auth/login/", {"email": email, "password": password}).status_code == 200
        assert client.get(API + "users/me/").json()["id"] == str(user.pk)
        assert client.get(API + f"accounts/{account_id}/balance/").json()["balance"] == "75000.00"
        assert client.get(API + "transactions/").json()["count"] == 2
        from apps.accounts.models import Account
        other_user = get_user_model().objects.get(email="a@example.invalid")
        other_account = Account.objects.create(owner=other_user, name="Aislamiento AC03", type="cash", currency="COP", opening_balance=0, opening_date=timezone.localdate())
        assert client.get(API + f"accounts/{other_account.pk}/balance/").status_code == 404

    def test_runtime_cannot_insert_or_promote_user_directly(self):
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT has_function_privilege(current_user, 'myfinnce_app.register_academic_user(uuid,text,text,text)', 'EXECUTE'),
                    has_any_column_privilege(current_user, 'myfinnce_app.users_user', 'INSERT'),
                    has_column_privilege(current_user, 'myfinnce_app.users_user', 'is_superuser', 'UPDATE'),
                    has_column_privilege(current_user, 'myfinnce_app.users_user', 'is_staff', 'UPDATE')
            """)
            self.assertEqual(cursor.fetchone(), (True, False, False, False))
        with self.assertRaises(DatabaseError), transaction.atomic(), connection.cursor() as cursor:
            cursor.execute("UPDATE myfinnce_app.users_user SET is_superuser = TRUE WHERE FALSE")
