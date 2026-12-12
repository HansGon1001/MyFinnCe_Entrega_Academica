"""Configuración común del arranque sin persistencia."""

from os import environ

from django.core.exceptions import ImproperlyConfigured


SECRET_KEY = environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY.strip():
    raise ImproperlyConfigured("DJANGO_SECRET_KEY debe definirse en el entorno.")

DEBUG = False
ALLOWED_HOSTS = [
    host.strip()
    for host in environ.get("DJANGO_ALLOWED_HOSTS", "").split(",")
    if host.strip()
]
if "*" in ALLOWED_HOSTS:
    raise ImproperlyConfigured("DJANGO_ALLOWED_HOSTS requiere hosts explícitos.")

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "django.contrib.sessions",
    "rest_framework",
    "apps.users",
    "apps.accounts",
    "apps.categories",
    "apps.transactions",
    "apps.dashboard",
]

AUTH_USER_MODEL = "users.User"
PASSWORD_HASHERS = ["django.contrib.auth.hashers.Argon2PasswordHasher"]
MIDDLEWARE = [
    "config.api.ApiMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
]
CSRF_FAILURE_VIEW = "config.api.csrf_failure"
CSRF_COOKIE_SECURE = True
CSRF_COOKIE_HTTPONLY = True
CSRF_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = True
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_AGE = 8 * 60 * 60
SESSION_SAVE_EVERY_REQUEST = False
LOGIN_RATE_LIMIT = environ.get("MYFINNCE_LOGIN_RATE_LIMIT", "0")
if LOGIN_RATE_LIMIT not in {"0", "1"}:
    raise ImproperlyConfigured("MYFINNCE_LOGIN_RATE_LIMIT debe ser 0 o 1.")
LOGIN_RATE_LIMIT_ENABLED = LOGIN_RATE_LIMIT == "1"
REGISTRATION_FLAG = environ.get("MYFINNCE_ENABLE_REGISTRATION", "0")
if REGISTRATION_FLAG not in {"0", "1"}:
    raise ImproperlyConfigured("MYFINNCE_ENABLE_REGISTRATION debe ser 0 o 1.")
REGISTRATION_ENABLED = REGISTRATION_FLAG == "1"
if REGISTRATION_ENABLED and not LOGIN_RATE_LIMIT_ENABLED:
    raise ImproperlyConfigured("El autorregistro requiere limitación de solicitudes.")
LOGIN_TRUSTED_PROXIES = tuple(environ.get("MYFINNCE_LOGIN_TRUSTED_PROXIES", "").split())
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["apps.users.authentication.ExpiringSessionAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "EXCEPTION_HANDLER": "config.api.handle_api_exception",
    "URL_FORMAT_OVERRIDE": None,
}
TIME_ZONE = "America/Bogota"
USE_TZ = True

# La persistencia es optativa y solo los perfiles locales pueden activarla.
DATABASES = {"default": {"ENGINE": "django.db.backends.dummy"}}
TEST_RUNNER = "config.database_tools.NoDatabaseTestRunner"

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
