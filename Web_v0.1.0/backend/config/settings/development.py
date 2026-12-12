"""Perfil de desarrollo local."""

from .base import *
from config.postgresql import local_databases


MYFINNCE_ENVIRONMENT = "development"
DATABASES = local_databases(MYFINNCE_ENVIRONMENT, DATABASES)
CSRF_COOKIE_SECURE = False
SESSION_COOKIE_SECURE = False
