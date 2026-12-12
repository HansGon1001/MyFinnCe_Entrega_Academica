from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.utils import timezone

from apps.users.models import LoginAttempt


class Command(BaseCommand):
    help = "Retira los contadores de autenticación caducados del destino local verificado."

    def handle(self, *args, **options):
        if connection.settings_dict["ENGINE"] != "config.postgresql":
            raise CommandError("Se requiere el adaptador PostgreSQL protegido.")
        count, _ = LoginAttempt.objects.filter(expires_at__lte=timezone.now()).delete()
        self.stdout.write(f"Contadores caducados retirados: {count}")
