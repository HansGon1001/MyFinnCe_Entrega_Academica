"""Perfil optativo para el despliegue académico."""

from .base import *
from config.azure_database import azure_databases


MYFINNCE_ENVIRONMENT = "azure"
DATABASES = azure_databases(DATABASES)

# Local migration/smoke processes use the Azure database without hosting HTTP.
# Only the deployed web process enables the hosted profile.
HOSTED = environ.get("MYFINNCE_HOSTED", "0")
if HOSTED not in {"0", "1"}:
    raise ImproperlyConfigured("MYFINNCE_HOSTED must be 0 or 1.")
if HOSTED == "1":
    import re
    from pathlib import Path

    hostname = environ.get("WEBSITE_HOSTNAME", "")
    if (
        not re.fullmatch(r"[a-z0-9][a-z0-9.-]*\.azurewebsites\.net", hostname)
        or ALLOWED_HOSTS != [hostname]
        or environ.get("MYFINNCE_ENABLE_AZURE") != "1"
        or "MYFINNCE_MIGRATION_TARGET" in environ
        or len(SECRET_KEY) < 50
        or not LOGIN_RATE_LIMIT_ENABLED
        or LOGIN_TRUSTED_PROXIES
    ):
        raise ImproperlyConfigured("Invalid hosted Azure configuration.")
    MYFINNCE_FRONTEND_ROOT = Path(__file__).resolve().parents[2] / "frontend_dist"
    ROOT_URLCONF = "config.azure_urls"
    CSRF_TRUSTED_ORIGINS = ["https://" + hostname]
    # Azure terminates TLS before forwarding HTTP to the application.
    # Enforce HTTPS-only at App Service; validate proxy behavior after deployment.
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_HSTS_SECONDS = 86400
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_REFERRER_POLICY = "same-origin"
    X_FRAME_OPTIONS = "DENY"
    MIDDLEWARE = [
        "django.middleware.security.SecurityMiddleware",
        *MIDDLEWARE,
        "django.middleware.clickjacking.XFrameOptionsMiddleware",
    ]
