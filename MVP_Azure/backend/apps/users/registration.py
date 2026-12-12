"""Academic opt-in registration, without broad INSERT privileges for the runtime role."""
from math import ceil
from uuid import uuid4

from django.contrib.auth.hashers import make_password
from django.db import connection, transaction
from django.utils import timezone
from rest_framework.exceptions import Throttled

from config.api import ApiError
from apps.categories.services import initialize_categories
from .login_limits import blocking_until, counter_key, locked_counter, record_failure, request_origin
from .managers import UserManager

REGISTRATION_LIMIT = 5


def reserve_registration(request):
    # Count every accepted request, including successful and malformed registration attempts.
    origin = request_origin(request)
    with transaction.atomic():
        counter = locked_counter(counter_key("registration-origin", origin))
        now = timezone.now()
        blocked = blocking_until(counter, REGISTRATION_LIMIT, now)
        if blocked is None:
            record_failure(counter, REGISTRATION_LIMIT, now)
    if blocked is not None:
        raise Throttled(wait=max(1, ceil((blocked - timezone.now()).total_seconds())))


def register_user(*, email, name, password):
    identifier = uuid4()
    # Parameterized call; the database function fixes all privilege-related columns.
    with transaction.atomic(), connection.cursor() as cursor:
        cursor.execute(
            "SELECT myfinnce_app.register_academic_user(%s, %s, %s, %s)",
            [identifier, UserManager.normalize_email(email), name, make_password(password)],
        )
        created = cursor.fetchone()[0]
        if created is not None:
            initialize_categories(created)
    if created is None:
        raise ApiError(409, "registration_conflict", "No se pudo crear la cuenta con esos datos. Si el correo ya está registrado, inicia sesión o usa otro correo.")
    return created
