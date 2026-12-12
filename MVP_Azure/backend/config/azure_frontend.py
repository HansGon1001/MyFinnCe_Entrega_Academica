"""Serve only the reviewed public PWA build, never arbitrary project files."""
import re
from pathlib import Path

from django.conf import settings
from django.http import FileResponse, Http404
from django.views.decorators.http import require_safe

APP_ROUTES = (
    "", "login", "dashboard", "cuentas", "categorias", "movimientos",
    "movimientos/nuevo", "perfil",
)
PUBLIC_FILES = {
    "offline.html": ("text/html", "public, max-age=300"),
    "icons/myfinnce-192.png": ("image/png", "public, max-age=300"),
    "icons/myfinnce-512.png": ("image/png", "public, max-age=300"),
    "icons/myfinnce-maskable-512.png": ("image/png", "public, max-age=300"),
    "manifest.webmanifest": ("application/manifest+json", "no-cache"),
    "service-worker.js": ("text/javascript", "no-cache"),
}
ASSET_TYPES = {"js": "text/javascript", "css": "text/css",
               "woff": "font/woff", "woff2": "font/woff2",
               "png": "image/png", "svg": "image/svg+xml"}
ASSET_NAME = re.compile(r"[A-Za-z0-9_.-]+-[A-Za-z0-9_-]{8,}\.(js|css|woff|woff2|png|svg)")


def serve_file(name, content_type, cache):
    root = Path(settings.MYFINNCE_FRONTEND_ROOT).resolve()
    path = (root / name).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise Http404
    response = FileResponse(path.open("rb"), content_type=content_type)
    response["Cache-Control"] = cache
    response["X-Content-Type-Options"] = "nosniff"
    return response


@require_safe
def app_shell(request):
    return serve_file("index.html", "text/html", "no-store, private")


@require_safe
def public_file(request, name):
    if name not in PUBLIC_FILES:
        raise Http404
    return serve_file(name, *PUBLIC_FILES[name])


@require_safe
def asset(request, name):
    match = ASSET_NAME.fullmatch(name)
    if not match:
        raise Http404
    return serve_file("assets/" + name, ASSET_TYPES[match.group(1)],
                      "public, max-age=31536000, immutable")
