import sys
import warnings
from getpass import GetPassWarning, getpass

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError, transaction

from apps.categories.services import create_initial_categories
from config.database_guard import Operation
from config.database_tools import migration_operation, refuse_database_lifecycle


DEMO_USERS = (
    ("a@example.invalid", "Titular A"),
    ("b@example.invalid", "Titular B"),
)


class Command(BaseCommand):
    help = "Crea dos titulares ficticios mediante el rol administrador temporal de DEV o TEST."

    def handle(self, *args, **options):
        if migration_operation.get() is not Operation.PROVISION_DEMO_USERS:
            refuse_database_lifecycle()
        if not sys.stdin.isatty():
            raise CommandError("Usa una terminal interactiva para introducir claves ficticias sin eco.")

        credentials = []
        with warnings.catch_warnings():
            warnings.simplefilter("error", GetPassWarning)
            try:
                for _, name in DEMO_USERS:
                    password = getpass(f"Clave ficticia para {name}: ")
                    if not password.strip() or password != getpass("Confirmar clave ficticia: "):
                        raise CommandError("Las claves deben ser no vacías y coincidir con su confirmación.")
                    credentials.append(password)
            except (GetPassWarning, EOFError):
                raise CommandError("No se pudo leer la clave sin eco.") from None
        if credentials[0] == credentials[1]:
            raise CommandError("Usa claves ficticias distintas para los dos titulares.")

        try:
            with transaction.atomic():
                for (email, name), password in zip(DEMO_USERS, credentials, strict=True):
                    user = get_user_model().objects.create_user(email=email, name=name, password=password)
                    create_initial_categories(user)
        except IntegrityError:
            raise CommandError("No se pudo provisionar el par. Comprueba si ya existe alguno de los titulares.") from None
        self.stdout.write(self.style.SUCCESS("Titulares ficticios A y B y sus categorías provisionados."))
