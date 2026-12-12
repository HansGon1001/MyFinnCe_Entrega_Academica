"""Perfil de pruebas sin persistencia."""

from .base import *
from config.postgresql import local_databases


MYFINNCE_ENVIRONMENT = "test"
DATABASES = local_databases(MYFINNCE_ENVIRONMENT, DATABASES)
if DATABASES["default"]["ENGINE"] == "config.postgresql":
    TEST_RUNNER = "config.database_tools.ReuseTestDatabaseRunner"
