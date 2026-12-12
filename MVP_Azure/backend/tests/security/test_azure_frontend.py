from runpy import run_module
from pathlib import Path

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.test import Client, override_settings


@pytest.fixture
def site(tmp_path):
    files = {
        "index.html": "<html>app shell</html>",
        "offline.html": "<html>offline</html>",
        "manifest.webmanifest": "{}",
        "service-worker.js": "/* worker */",
        "icons/myfinnce-192.png": "public",
        "assets/index-AbCd1234.js": "/* bundle */",
        "secret.txt": "not public",
    }
    for name, content in files.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    with override_settings(ROOT_URLCONF="config.azure_urls",
                           MYFINNCE_FRONTEND_ROOT=tmp_path):
        yield Client()


@pytest.mark.parametrize("route", ["/", "/login", "/dashboard", "/cuentas",
                                    "/categorias", "/movimientos", "/movimientos/nuevo", "/perfil"])
def test_app_shell_is_not_cacheable(site, route):
    response = site.get(route)
    assert response.status_code == 200
    assert response["Cache-Control"] == "no-store, private"
    assert b"app shell" in b"".join(response.streaming_content)


@pytest.mark.parametrize("route,kind,cache", [
    ("/offline.html", "text/html", "public, max-age=300"),
    ("/icons/myfinnce-192.png", "image/png", "public, max-age=300"),
    ("/manifest.webmanifest", "application/manifest+json", "no-cache"),
    ("/service-worker.js", "text/javascript", "no-cache"),
    ("/assets/index-AbCd1234.js", "text/javascript", "public, max-age=31536000, immutable"),
])
def test_public_files(site, route, kind, cache):
    response = site.get(route)
    assert response.status_code == 200
    assert response["Content-Type"] == kind
    assert response["Cache-Control"] == cache
    assert "cookie" not in response.get("Vary", "").lower()
    response.close()


@pytest.mark.parametrize("route", ["/secret.txt", "/assets/secret.txt",
                                    "/assets/index-AbCd1234.js.map", "/assets/../secret.txt",
                                    "/api/v1/missing/", "/api/other", "/unknown"])
def test_no_arbitrary_files_or_api_fallback(site, route):
    response = site.get(route)
    assert response.status_code == 404
    assert not response.streaming
    if route.startswith("/api/v1/"):
        assert response["Cache-Control"] == "no-store, private"
        assert response["Content-Type"] == "application/json"


def test_api_and_write_method_are_separate(site):
    response = site.get("/api/v1/auth/options/")
    assert response.status_code == 200
    assert response["Cache-Control"] == "no-store, private"
    assert site.post("/dashboard").status_code == 405


def hosted_env(monkeypatch):
    hostname = "myfinnce-test.azurewebsites.net"
    monkeypatch.setenv("MYFINNCE_HOSTED", "1")
    monkeypatch.setenv("MYFINNCE_ENABLE_AZURE", "1")
    monkeypatch.setenv("MYFINNCE_ENABLE_POSTGRESQL", "0")
    monkeypatch.setenv("WEBSITE_HOSTNAME", hostname)
    monkeypatch.setenv("DJANGO_ALLOWED_HOSTS", hostname)
    monkeypatch.setenv("DJANGO_SECRET_KEY", "unit-test-only-" * 5)
    monkeypatch.setenv("MYFINNCE_LOGIN_RATE_LIMIT", "1")
    monkeypatch.setenv("MYFINNCE_ENABLE_REGISTRATION", "1")
    return hostname


def test_hosted_settings(monkeypatch):
    hostname = hosted_env(monkeypatch)
    # base settings are cached by Django during tests; patch only the common values.
    from config.settings import base
    monkeypatch.setattr(base, "SECRET_KEY", "unit-test-only-" * 5)
    monkeypatch.setattr(base, "ALLOWED_HOSTS", [hostname])
    monkeypatch.setattr(base, "LOGIN_RATE_LIMIT_ENABLED", True)
    monkeypatch.setattr(base, "LOGIN_TRUSTED_PROXIES", ())
    config = run_module("config.settings.azure")
    assert config["ROOT_URLCONF"] == "config.azure_urls"
    assert config["CSRF_TRUSTED_ORIGINS"] == ["https://" + hostname]
    assert config["CSRF_COOKIE_SECURE"] and config["SESSION_COOKIE_SECURE"]
    assert config["DEBUG"] is False
    assert config["SECURE_PROXY_SSL_HEADER"] == ("HTTP_X_FORWARDED_PROTO", "https")


def test_hosted_rejects_host_mismatch(monkeypatch):
    hosted_env(monkeypatch)
    from config.settings import base
    monkeypatch.setattr(base, "ALLOWED_HOSTS", ["wrong.example.invalid"])
    with pytest.raises(ImproperlyConfigured, match="hosted Azure"):
        run_module("config.settings.azure")
