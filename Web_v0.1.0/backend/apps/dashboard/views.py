from rest_framework.response import Response
from rest_framework.views import APIView

from apps.transactions.serializers import MovementFilters
from config.api import validate_query

from .queries import dashboard
from .serializers import DashboardSerializer


class DashboardView(APIView):
    def get(self, request):
        filters = validate_query(request, MovementFilters)
        return Response(DashboardSerializer(dashboard(request.user, filters)).data)
