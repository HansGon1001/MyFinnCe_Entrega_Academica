from rest_framework.response import Response
from rest_framework.views import APIView

from config.api import catalog_page, owned_or_404, validate_query

from .models import Category
from .serializers import CategoryChangeSerializer, CategoryQuery, CategorySerializer, NewCategorySerializer
from .services import change_category, create_category


class CategoriesView(APIView):
    def get(self, request):
        query = validate_query(request, CategoryQuery)
        categories = Category.objects.filter(owner=request.user).select_related("parent", "template")
        if "type" in query:
            categories = categories.filter(type=query["type"])
        return catalog_page(request, categories, query, CategorySerializer)

    def post(self, request):
        validate_query(request)
        serializer = NewCategorySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        category = create_category(request.user, **serializer.validated_data)
        return Response(CategorySerializer(category).data, status=201)


class CategoryDetailView(APIView):
    def get(self, request, id):
        validate_query(request)
        category = owned_or_404(Category.objects.select_related("parent", "template"), request.user, id)
        return Response(CategorySerializer(category).data)

    def patch(self, request, id):
        validate_query(request)
        serializer = CategoryChangeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        category = change_category(request.user, id, **serializer.validated_data)
        return Response(CategorySerializer(category).data)
