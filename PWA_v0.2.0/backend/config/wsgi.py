"""Punto de entrada WSGI con perfil explícito en el entorno del proceso."""

from django.core.wsgi import get_wsgi_application


application = get_wsgi_application()
