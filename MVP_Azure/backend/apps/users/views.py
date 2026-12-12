from django.contrib.auth import authenticate, login, logout
from django.conf import settings
from django.middleware.csrf import get_token
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from config.api import ApiError, StrictSerializer, validate_query

from .authentication import start_session
from .login_limits import authenticate_with_limit
from .serializers import LoginSerializer, RegistrationSerializer, UserSerializer
from .registration import register_user, reserve_registration


class CsrfView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        validate_query(request)
        origin = request.headers.get("Origin")
        if origin is not None and origin != f"{request.scheme}://{request.get_host()}":
            raise ApiError(403, "csrf_failed", "La verificación CSRF falló.")
        return Response({"csrf_token": get_token(request._request)})


@method_decorator(csrf_protect, name="dispatch")
class LoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        validate_query(request)
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        http_request = request._request
        login_backend = authenticate_with_limit if settings.LOGIN_RATE_LIMIT_ENABLED else authenticate
        user = login_backend(http_request, **serializer.validated_data)
        if user is None:
            raise ApiError(401, "invalid_credentials", "Correo o contraseña incorrectos.")
        previous_key = request.session.session_key
        login(http_request, user)
        if request.session.session_key == previous_key:
            request.session.cycle_key()
        start_session(http_request)
        return Response(UserSerializer(user).data)


class AccessOptionsView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        validate_query(request)
        return Response({"registration": settings.REGISTRATION_ENABLED})


@method_decorator(csrf_protect, name="dispatch")
class RegistrationView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        if not settings.REGISTRATION_ENABLED:
            raise ApiError(404, "not_found", "El registro no está habilitado.")
        if request.user.is_authenticated:
            raise ApiError(409, "active_session", "Cierra la sesión antes de crear otra cuenta.")
        validate_query(request)
        reserve_registration(request._request)
        serializer = RegistrationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        register_user(**serializer.validated_data)
        return Response({"created": True}, status=201)


class LogoutView(APIView):
    def post(self, request):
        validate_query(request)
        StrictSerializer(data=request.data).is_valid(raise_exception=True)
        logout(request._request)
        return Response(status=204)


class CurrentUserView(APIView):
    def get(self, request):
        validate_query(request)
        return Response(UserSerializer(request.user).data)
