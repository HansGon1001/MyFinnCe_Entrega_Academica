from rest_framework.response import Response
from rest_framework.views import APIView

from config.api import CatalogQuery, catalog_page, owned_or_404, validate_query

from .catalog import change_catalog_item
from .models import Account
from .serializers import AccountSerializer, CatalogChangeSerializer, NewAccountSerializer
from .services import create_account


class AccountsView(APIView):
    def get(self, request):
        query = validate_query(request, CatalogQuery)
        accounts = Account.objects.filter(owner=request.user)
        return catalog_page(request, accounts, query, AccountSerializer)

    def post(self, request):
        validate_query(request)
        serializer = NewAccountSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        account = create_account(request.user, **serializer.validated_data)
        return Response(AccountSerializer(account).data, status=201)


class AccountDetailView(APIView):
    def get(self, request, id):
        validate_query(request)
        account = owned_or_404(Account.objects.all(), request.user, id)
        return Response(AccountSerializer(account).data)

    def patch(self, request, id):
        validate_query(request)
        serializer = CatalogChangeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        account = change_catalog_item(Account, request.user, id, **serializer.validated_data)
        return Response(AccountSerializer(account).data)
