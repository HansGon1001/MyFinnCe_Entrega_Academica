"""Shared validation, pagination and error handling for the v1 API."""

import logging
import re
from datetime import date
from decimal import Decimal
from time import monotonic
from uuid import uuid4

from django.core.exceptions import SuspiciousOperation
from django.core.paginator import EmptyPage, Paginator
from django.db import OperationalError
from django.http import Http404, JsonResponse
from rest_framework import serializers
from rest_framework.exceptions import APIException, ErrorDetail, NotFound, ValidationError
from rest_framework.response import Response

from .database_guard import DatabaseGuardError
from .money import CENT


logger = logging.getLogger(__name__)
MONEY_PATTERN = re.compile(r"(?:0|[1-9][0-9]{0,15})(?:\.[0-9]{1,2})?")
DATE_PATTERN = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
ERRORS = {
    400: ("invalid_input", "Revisa los datos de la solicitud."),
    401: ("not_authenticated", "Se requiere una sesión válida."),
    403: ("permission_denied", "La operación no está permitida."),
    404: ("not_found", "No se encontró el recurso."),
    405: ("method_not_allowed", "El método no está habilitado."),
    406: ("not_acceptable", "La respuesta está disponible como JSON."),
    409: ("conflict", "La operación entra en conflicto con el estado actual."),
    415: ("unsupported_media_type", "Envía el cuerpo como JSON."),
    429: ("throttled", "Espera antes de volver a intentar."),
    500: ("server_error", "Ocurrió un error interno."),
    503: ("temporarily_unavailable", "El servicio no está disponible temporalmente."),
}


class ApiError(APIException):
    def __init__(self, status_code, code, message):
        self.status_code = status_code
        if status_code == 401:
            self.auth_header = "Session"
        super().__init__(message, code)


def error_payload(request, status_code, *, code=None, message=None, fields=None):
    default_code, default_message = ERRORS.get(status_code, ERRORS[500])
    return {"error": {
        "code": code or default_code,
        "message": message or default_message,
        "fields": fields or {},
        "request_id": request.request_id,
    }}


def handle_api_exception(exc, context):
    from rest_framework.views import exception_handler

    request = context["request"]
    if isinstance(exc, OperationalError):
        sqlstate = getattr(exc.__cause__, "sqlstate", None) or ""
        if not sqlstate or sqlstate.startswith("08") or sqlstate in {"40001", "40P01", "55P03", "57P01", "57P02", "57P03"}:
            return Response(error_payload(request, 503), status=503)
    if isinstance(exc, SuspiciousOperation):
        return Response(error_payload(request, 400), status=400)
    response = exception_handler(exc, context)
    if response is None:
        if isinstance(exc, DatabaseGuardError):
            # Las razones de la guarda son mensajes estáticos, sin credenciales.
            logger.error("api request_id=%s failure=DatabaseGuardError reason=%s", request.request_id, str(exc))
        else:
            logger.error("api request_id=%s failure=%s", request.request_id, type(exc).__name__)
        return Response(error_payload(request, 500), status=500)
    details = {}
    if isinstance(exc, ApiError):
        details = {"code": exc.detail.code, "message": str(exc.detail)}
    elif isinstance(exc, ValidationError) and isinstance(exc.detail, dict):
        fields = {name: [item.code for item in errors] for name, errors in exc.detail.items()}
        details["fields"] = fields
        if "invalid_amount" in fields.get("amount", []) or "scale" in fields.get("amount", []):
            details.update(code="invalid_amount", message="Revisa el importe.")
    response.data = error_payload(request, response.status_code, **details)
    return response


def csrf_failure(request, reason=""):
    return JsonResponse(error_payload(request, 403, code="csrf_failed", message="La verificación CSRF falló."), status=403)


class ApiMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.request_id = str(uuid4())
        started = monotonic()
        response = self.get_response(request)
        if request.path_info.startswith("/api/v1/"):
            if response.status_code >= 400 and response.headers.get("Content-Type") != "application/json":
                response = JsonResponse(error_payload(request, response.status_code), status=response.status_code)
            response.headers["X-Request-ID"] = request.request_id
            response.headers["Cache-Control"] = "no-store, private"
            route = getattr(request.resolver_match, "route", None) or "unmatched"
            logger.info("api request_id=%s route=%s status=%s duration_ms=%.1f",
                        request.request_id, route, response.status_code, (monotonic() - started) * 1000)
        return response


class StrictSerializer(serializers.Serializer):
    def to_internal_value(self, data):
        if not isinstance(data, dict):
            raise ValidationError({"non_field_errors": [ErrorDetail("Se requiere un objeto JSON.", code="invalid")]})
        if set(data) - self.fields.keys():
            raise ValidationError({"non_field_errors": [ErrorDetail("Hay campos desconocidos.", code="unknown_field")]})
        return super().to_internal_value(data)


class TextField(serializers.CharField):
    def to_internal_value(self, data):
        if not isinstance(data, str):
            self.fail("invalid")
        return super().to_internal_value(data)


class UUIDField(serializers.UUIDField):
    def to_internal_value(self, data):
        if not isinstance(data, str) or not re.fullmatch(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", data):
            self.fail("invalid")
        return super().to_internal_value(data)


class MoneyField(serializers.Field):
    def __init__(self, *, positive=False, **kwargs):
        self.positive = positive
        super().__init__(**kwargs)

    def to_internal_value(self, data):
        if not isinstance(data, str) or not MONEY_PATTERN.fullmatch(data):
            code = "invalid_amount"
            if isinstance(data, str) and re.fullmatch(r"(?:0|[1-9][0-9]{0,15})\.[0-9]{3,}", data):
                code = "scale"
            raise ValidationError("Usa una cadena decimal válida con hasta dos decimales.", code=code)
        amount = Decimal(data).quantize(CENT)
        if self.positive and amount <= 0:
            raise ValidationError("El importe debe ser positivo.", code="invalid_amount")
        return amount

    def to_representation(self, value):
        return format(value, ".2f")


class IsoDateField(serializers.DateField):
    def to_internal_value(self, data):
        if not isinstance(data, str) or not DATE_PATTERN.fullmatch(data):
            self.fail("invalid", format="YYYY-MM-DD")
        try:
            return date.fromisoformat(data)
        except ValueError:
            self.fail("invalid", format="YYYY-MM-DD")


def validate_query(request, serializer_class=StrictSerializer):
    data = {}
    for name, values in request.query_params.lists():
        if len(values) != 1:
            raise ValidationError({"non_field_errors": [ErrorDetail("Hay parámetros repetidos.", code="duplicate_parameter")]})
        data[name] = values[0]
    serializer = serializer_class(data=data)
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


class QueryIntegerField(serializers.IntegerField):
    def to_internal_value(self, data):
        if not isinstance(data, str) or not re.fullmatch(r"[0-9]{1,19}", data):
            self.fail("invalid")
        return super().to_internal_value(data)


class PageQuery(StrictSerializer):
    page = QueryIntegerField(default=1, min_value=1)
    page_size = QueryIntegerField(default=25, min_value=1, max_value=100)


class CatalogQuery(PageQuery):
    active = serializers.ChoiceField(choices=("true", "false", "all"), default="true")


def paginated_response(request, queryset, query, serializer_class):
    paginator = Paginator(queryset, query["page_size"])
    try:
        page = paginator.page(query["page"])
    except EmptyPage:
        raise NotFound() from None

    def link(number):
        params = request.query_params.copy()
        params["page"] = number
        return f"{request.path}?{params.urlencode()}"

    return Response({
        "count": paginator.count,
        "next": link(page.next_page_number()) if page.has_next() else None,
        "previous": link(page.previous_page_number()) if page.has_previous() else None,
        "results": serializer_class(page.object_list, many=True).data,
    })


def catalog_page(request, queryset, query, serializer_class):
    if query["active"] != "all":
        queryset = queryset.filter(active=query["active"] == "true")
    return paginated_response(request, queryset.order_by("name", "id"), query, serializer_class)


def owned_or_404(queryset, user, resource_id):
    try:
        return queryset.get(owner=user, pk=resource_id)
    except queryset.model.DoesNotExist:
        raise Http404 from None
