from rest_framework.response import Response
from rest_framework.views import APIView

from config.api import CatalogQuery, catalog_page, owned_or_404, validate_query
from .models import MovementTemplate
from .template_serializers import TemplateChange, TemplateInput, TemplateSerializer
from .template_services import change_template, create_template


def templates():
    return MovementTemplate.objects.select_related("account", "category__parent")


class TemplatesView(APIView):
    def get(self, request):
        query = validate_query(request, CatalogQuery)
        return catalog_page(request, templates().filter(owner=request.user), query, TemplateSerializer)

    def post(self, request):
        validate_query(request)
        serializer = TemplateInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        item = create_template(request.user, **serializer.validated_data)
        return Response(TemplateSerializer(item).data, status=201)


class TemplateDetailView(APIView):
    def get(self, request, id):
        validate_query(request)
        return Response(TemplateSerializer(owned_or_404(templates(), request.user, id)).data)

    def patch(self, request, id):
        validate_query(request)
        serializer = TemplateChange(data=request.data)
        serializer.is_valid(raise_exception=True)
        item = change_template(request.user, id, **serializer.validated_data)
        return Response(TemplateSerializer(item).data)
