"""Guarded TEST only. All test writes are rolled back by TestCase."""
from secrets import token_urlsafe
from uuid import uuid4

from django.db import DatabaseError, connection, transaction
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from apps.categories.models import Category
from apps.transactions.models import MovementTemplate, Transaction
from apps.users.registration import register_user

API = "/api/v1/"


@override_settings(REGISTRATION_ENABLED=True, LOGIN_RATE_LIMIT_ENABLED=True)
class TemplateIntegrationTests(TestCase):
    def write(self, client, route, data, method="post"):
        token=client.get(API+"auth/csrf/").json()["csrf_token"]
        return getattr(client,method)(API+route,data,content_type="application/json",
            HTTP_X_CSRFTOKEN=token,REMOTE_ADDR="192.0.2.219")

    def make_user(self):
        email="ac04b-"+uuid4().hex+"@example.invalid"
        password=token_urlsafe(24)
        owner=register_user(name="Ficticio",email=email,password=password)
        client=Client(enforce_csrf_checks=True)
        self.assertEqual(self.write(client,"auth/login/",{"email":email,"password":password}).status_code,200)
        fuel=Category.objects.get(owner_id=owner,template__code="E04.01")
        return owner,client,fuel

    def test_template_crud_isolation_and_no_movement(self):
        owner,client,fuel=self.make_user()
        other,other_client,other_fuel=self.make_user()
        data={"name":"Campus","type":"expense","category_id":str(fuel.id),"account_id":None,"description":"Viaje"}
        r=self.write(client,"movement-templates/",data)
        self.assertEqual(r.status_code,201,r.content)
        item=r.json()
        self.assertTrue(item["available"])
        self.assertEqual(self.write(client,"movement-templates/",{**data,"name":"CAMPUS"}).status_code,409)
        self.assertEqual(self.write(client,"movement-templates/",{**data,"name":"Ajena","category_id":str(other_fuel.id)}).status_code,404)
        self.assertEqual(other_client.get(API+"movement-templates/?active=all").json()["count"],0)
        route="movement-templates/"+item["id"]+"/"
        self.assertEqual(other_client.get(API+route).status_code,404)
        self.assertEqual(self.write(other_client,route,{"revision":1,"name":"Ajena"},"patch").status_code,404)
        self.assertEqual(self.write(client,route,{"revision":1,"name":"Universidad"},"patch").status_code,200)
        self.assertEqual(self.write(client,route,{"revision":1,"description":"Antigua"},"patch").status_code,409)
        root=fuel.parent
        self.assertEqual(self.write(client,f"categories/{root.id}/",{"revision":1,"active":False},"patch").status_code,200)
        self.assertFalse(client.get(API+route).json()["available"])
        self.assertEqual(self.write(client,f"categories/{root.id}/",{"revision":2,"active":True},"patch").status_code,200)
        self.assertTrue(client.get(API+route).json()["available"])
        self.assertEqual(self.write(client,route,{"revision":2,"active":False},"patch").status_code,200)
        self.assertEqual(client.get(API+"movement-templates/").json()["count"],0)
        self.assertEqual(client.get(API+"movement-templates/?active=all").json()["count"],1)
        self.assertEqual(self.write(client,route,{"revision":3,"active":True},"patch").status_code,400)
        self.assertEqual(self.write(client,route,{"revision":3,"name":"Otro"},"patch").status_code,409)
        self.assertEqual(self.write(client,route,{},"delete").status_code,405)
        self.assertFalse(Transaction.objects.filter(owner_id=owner).exists())

    def test_account_ownership_and_availability(self):
        owner,client,fuel=self.make_user()
        other,other_client,_=self.make_user()
        data={"name":"Caja","type":"cash","currency":"COP","opening_balance":"0.00","opening_date":str(timezone.localdate())}
        account=self.write(client,"accounts/",data).json()
        alien=self.write(other_client,"accounts/",data).json()
        payload={"name":"Campus","type":"expense","category_id":str(fuel.id),"description":"Viaje"}
        self.assertEqual(self.write(client,"movement-templates/",{**payload,"account_id":alien["id"]}).status_code,404)
        r=self.write(client,"movement-templates/",{**payload,"account_id":account["id"]})
        self.assertEqual(r.status_code,201,r.content)
        item=r.json()
        self.assertEqual(self.write(client,f"accounts/{account['id']}/",{"revision":1,"active":False},"patch").status_code,200)
        self.assertFalse(client.get(API+f"movement-templates/{item['id']}/").json()["available"])
        self.assertEqual(self.write(client,f"movement-templates/{item['id']}/",{"revision":1,"account_id":None},"patch").status_code,200)
        self.assertTrue(client.get(API+f"movement-templates/{item['id']}/").json()["available"])

    def test_database_composite_fks_and_permissions(self):
        owner,client,fuel=self.make_user()
        other,other_client,other_fuel=self.make_user()
        with self.assertRaises(DatabaseError), transaction.atomic():
            MovementTemplate.objects.create(owner_id=owner,name="Ajena",type="expense",category_id=other_fuel.id,description="Ficticio")
        with self.assertRaises(DatabaseError), transaction.atomic():
            MovementTemplate.objects.create(owner_id=owner,name="Incompatible",type="income",category_id=fuel.id,description="Ficticio")
        with connection.cursor() as cursor:
            cursor.execute("""SELECT
                has_table_privilege(current_user,'myfinnce_app.transactions_movementtemplate','SELECT'),
                has_column_privilege(current_user,'myfinnce_app.transactions_movementtemplate','owner_id','INSERT'),
                has_column_privilege(current_user,'myfinnce_app.transactions_movementtemplate','owner_id','UPDATE'),
                has_column_privilege(current_user,'myfinnce_app.transactions_movementtemplate','id','UPDATE'),
                has_table_privilege(current_user,'myfinnce_app.transactions_movementtemplate','DELETE'),
                has_table_privilege(current_user,'myfinnce_app.transactions_movementtemplate','INSERT'),
                has_table_privilege(current_user,'myfinnce_app.transactions_movementtemplate','UPDATE')""")
            self.assertEqual(cursor.fetchone(),(True,True,False,False,False,False,False))
