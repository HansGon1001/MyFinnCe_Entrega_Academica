"""AC04 real integration on guarded TEST only; serial rollback-only TestCase."""
from decimal import Decimal
from secrets import token_urlsafe
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.db import DatabaseError, connection, transaction
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from apps.categories.models import Category, CategoryTemplate
from apps.users.registration import register_user

API = "/api/v1/"


@override_settings(REGISTRATION_ENABLED=True, LOGIN_RATE_LIMIT_ENABLED=True)
class AC04CatalogTests(TestCase):
    def post(self, client, route, data, method="post", key=None):
        token = client.get(API + "auth/csrf/").json()["csrf_token"]
        headers = {"HTTP_X_CSRFTOKEN": token, "REMOTE_ADDR": "192.0.2.218"}
        if key:
            headers["HTTP_IDEMPOTENCY_KEY"] = str(key)
        return getattr(client, method)(API + route, data, content_type="application/json", **headers)

    def make_user(self):
        email = "ac04-" + uuid4().hex + "@example.invalid"
        password = token_urlsafe(24)
        identifier = register_user(name="Evaluador ficticio", email=email, password=password)
        client = Client(enforce_csrf_checks=True)
        self.assertEqual(self.post(client, "auth/login/", {"email":email,"password":password}).status_code, 200)
        return identifier, client

    def test_catalog_hierarchy_paging_and_owner(self):
        a, client = self.make_user()
        b, other = self.make_user()
        self.assertEqual(CategoryTemplate.objects.count(), 99)
        self.assertEqual(Category.objects.filter(owner_id=a, template__isnull=False).count(), 99)
        self.assertEqual(Category.objects.filter(owner_id=a, parent__isnull=True).count(), 19)
        self.assertEqual(client.get(API+"accounts/").json()["count"], 0)
        root = Category.objects.get(owner_id=a, template__code="E04")
        child = Category.objects.get(owner_id=a, template__code="E04.01")
        other_root = Category.objects.get(owner_id=b, template__code="E04")
        for name, parent in (("ZZ Campus",root.id),("ZZ Propia",None)):
            r=self.post(client,"categories/",{"name":name,"type":"expense","parent_id":str(parent) if parent else None})
            self.assertEqual(r.status_code,201,r.content)
        page1=client.get(API+"categories/?active=all&page_size=100").json()
        self.assertEqual(page1["count"],101)
        self.assertEqual(len(page1["results"]),100)
        page2=client.get(page1["next"]).json()
        self.assertEqual(len(page2["results"]),1)
        self.assertEqual(page2["results"][0]["name"],"ZZ Propia")
        self.assertEqual(other.get(API+f"categories/{root.id}/").status_code,404)
        self.assertEqual(self.post(client,"categories/",{"name":"Ajena","type":"expense","parent_id":str(other_root.id)}).status_code,404)
        self.assertEqual(self.post(client,"categories/",{"name":"Tercer nivel","type":"expense","parent_id":str(child.id)}).status_code,400)
        self.assertEqual(self.post(client,"categories/",{"name":"combustible","type":"expense","parent_id":str(root.id)}).status_code,409)
        self.assertEqual(self.post(client,f"categories/{root.id}/",{"revision":1,"name":"Cambiada"},method="patch").status_code,409)
        with self.assertRaises(DatabaseError), transaction.atomic():
            Category.objects.filter(pk=root.id).update(name="Falsificada")

    def test_atomic_registration_failure(self):
        email="rollback-"+uuid4().hex+"@example.invalid"
        with patch("apps.users.registration.initialize_categories",side_effect=RuntimeError("fixture")):
            with self.assertRaises(RuntimeError):
                register_user(name="Ficticio",email=email,password=token_urlsafe(24))
        self.assertFalse(get_user_model().objects.filter(email=email).exists())

    def test_financial_hierarchy_hide_restore_and_idempotency(self):
        owner, client = self.make_user()
        salary=Category.objects.get(owner_id=owner,template__code="I01.01")
        root=Category.objects.get(owner_id=owner,template__code="E04")
        child=Category.objects.get(owner_id=owner,template__code="E04.01")
        today=timezone.localdate().isoformat()
        account=self.post(client,"accounts/",{"name":"Caja AC04","type":"cash","currency":"COP","opening_balance":"0.00","opening_date":today})
        self.assertEqual(account.status_code,201,account.content)
        account_id=account.json()["id"]
        data={"account_id":account_id,"category_id":str(salary.id),"type":"income","amount":"100000.00","currency":"COP","effective_date":today,"description":"Ingreso ficticio"}
        self.assertEqual(self.post(client,"transactions/",data,key=uuid4()).status_code,201)
        expense={**data,"category_id":str(child.id),"type":"expense","amount":"25000.00","description":"Gasto ficticio"}
        key=uuid4()
        self.assertEqual(self.post(client,"transactions/",expense,key=key).status_code,201)
        self.assertEqual(client.get(API+f"accounts/{account_id}/balance/").json()["balance"],"75000.00")
        self.assertEqual(client.get(API+f"transactions/?category_id={root.id}&category_scope=subtree").json()["count"],1)
        self.assertEqual(client.get(API+f"transactions/?category_id={root.id}").json()["count"],0)
        self.assertEqual(self.post(client,f"categories/{root.id}/",{"revision":1,"active":False},method="patch").status_code,200)
        self.assertFalse(client.get(API+f"categories/{child.id}/").json()["effective_active"])
        self.assertEqual(self.post(client,"transactions/",expense,key=key).status_code,200)
        self.assertEqual(self.post(client,"transactions/",expense,key=uuid4()).status_code,409)
        self.assertEqual(client.get(API+"transactions/").json()["count"],2)
        self.assertEqual(self.post(client,f"categories/{root.id}/",{"revision":2,"active":True},method="patch").status_code,200)
        self.assertTrue(client.get(API+f"categories/{child.id}/").json()["effective_active"])
        self.assertEqual(client.get(API+f"accounts/{account_id}/balance/").json()["balance"],"75000.00")
        # Dashboard snapshot remains a connected acceptance outside TestCase.

    def test_runtime_permissions(self):
        with connection.cursor() as cursor:
            cursor.execute("""SELECT
                has_table_privilege(current_user,'myfinnce_app.categories_categorytemplate','SELECT'),
                has_any_column_privilege(current_user,'myfinnce_app.categories_categorytemplate','INSERT'),
                has_any_column_privilege(current_user,'myfinnce_app.categories_categorytemplate','UPDATE'),
                has_table_privilege(current_user,'myfinnce_app.categories_categorytemplate','DELETE'),
                has_schema_privilege(current_user,'myfinnce_app','CREATE')""")
            self.assertEqual(cursor.fetchone(),(True,False,False,False,False))
            cursor.execute("""SELECT
                has_column_privilege(current_user,'myfinnce_app.categories_category','parent_id','INSERT'),
                has_column_privilege(current_user,'myfinnce_app.categories_category','template_id','INSERT'),
                has_column_privilege(current_user,'myfinnce_app.categories_category','parent_id','UPDATE'),
                has_column_privilege(current_user,'myfinnce_app.categories_category','template_id','UPDATE'),
                has_table_privilege(current_user,'myfinnce_app.categories_category','INSERT'),
                has_table_privilege(current_user,'myfinnce_app.categories_category','UPDATE'),
                has_table_privilege(current_user,'myfinnce_app.categories_category','DELETE')""")
            self.assertEqual(cursor.fetchone(),(True,True,False,False,False,False,False))
