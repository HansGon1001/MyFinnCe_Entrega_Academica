"""Same-origin API and explicit PWA routes for the hosted profile."""
from django.urls import path

from config.urls import urlpatterns as api_patterns
from config.azure_frontend import APP_ROUTES, PUBLIC_FILES, app_shell, asset, public_file

urlpatterns = [
    *api_patterns,
    *(path(route, app_shell) for route in APP_ROUTES),
    *(path(name, public_file, {"name": name}) for name in PUBLIC_FILES),
    path("assets/<str:name>", asset),
]
