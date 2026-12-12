from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Account
from config.api import ApiError, owned_or_404, paginated_response, validate_query

from .queries import HISTORY_ORDER, filtered_movements, history, with_balances
from .serializers import BalanceSerializer, HistoryQuery, MovementHeaders, MovementSerializer, NewMovementSerializer
from .services import MovementRejected, register_movement


MOVEMENT_ERRORS = {
    "not_found": (404, "No se encontró el recurso."),
    "archived": (409, "La cuenta o categoría está archivada."),
    "incompatible_category": (400, "La categoría no corresponde al tipo de movimiento."),
    "effective_date_out_of_range": (400, "La fecha debe estar entre la apertura de la cuenta y hoy."),
    "insufficient_funds": (409, "El saldo no cubre el gasto."),
    "idempotency_conflict": (409, "La clave ya pertenece a un movimiento con datos diferentes."),
}


class TransactionsView(APIView):
    def get(self, request):
        query = validate_query(request, HistoryQuery)
        movements = filtered_movements(request.user, query).select_related("entry__account", "category__parent")
        return paginated_response(request, movements.order_by(*HISTORY_ORDER), query, MovementSerializer)

    def post(self, request):
        validate_query(request)
        headers = MovementHeaders(data={"idempotency_key": request.headers.get("Idempotency-Key")})
        headers.is_valid(raise_exception=True)
        serializer = NewMovementSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            movement, created = register_movement(
                request.user, headers.validated_data["idempotency_key"], **serializer.validated_data,
            )
        except MovementRejected as rejection:
            status, message = MOVEMENT_ERRORS[rejection.code]
            raise ApiError(status, rejection.code, message) from None
        return Response(MovementSerializer(movement).data, status=201 if created else 200)


class MovementDetailView(APIView):
    def get(self, request, id):
        validate_query(request)
        movement = owned_or_404(history(request.user), request.user, id)
        return Response(MovementSerializer(movement).data)


class AccountBalanceView(APIView):
    def get(self, request, id):
        validate_query(request)
        account = owned_or_404(with_balances(Account.objects.all()), request.user, id)
        return Response(BalanceSerializer(account).data)
