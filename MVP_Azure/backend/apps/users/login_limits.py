from datetime import datetime, timedelta
from ipaddress import IPv6Address, ip_address
from math import ceil

from django.conf import settings
from django.contrib.auth import authenticate
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import salted_hmac
from rest_framework.exceptions import Throttled

from config.api import ApiError

from .managers import UserManager
from .models import LoginAttempt


WINDOW = timedelta(minutes=5)
IDENTITY_LIMIT = 5
ORIGIN_LIMIT = 30


def normalized_ip(value):
    if not value or "%" in value:
        raise ValueError("Se requiere una dirección IP sin zona.")
    address = ip_address(value)
    if isinstance(address, IPv6Address) and address.ipv4_mapped is not None:
        return address.ipv4_mapped
    return address


def request_origin(request):
    try:
        peer = normalized_ip(request.META.get("REMOTE_ADDR"))
        proxies = tuple(normalized_ip(item) for item in settings.LOGIN_TRUSTED_PROXIES)
        if peer in proxies:
            # El último proxy autorizado sobrescribe X-Forwarded-For con una sola dirección.
            source = normalized_ip(request.META.get("HTTP_X_FORWARDED_FOR", "").strip())
            if source in proxies:
                raise ValueError("El origen no puede ser un proxy autorizado.")
            return str(source)
        return str(peer)
    except ValueError:
        raise ApiError(400, "invalid_origin", "No se pudo validar el origen de la solicitud.") from None


def counter_key(scope, value):
    return salted_hmac(f"myfinnce.login.{scope}", value, algorithm="sha256").hexdigest()


def locked_counter(key):
    counter, _ = LoginAttempt.objects.select_for_update().get_or_create(
        key=key, defaults={"expires_at": timezone.now},
    )
    return counter


def blocking_until(counter, limit, now):
    return counter.expires_at if len(counter.failures) >= limit and counter.expires_at > now else None


def record_failure(counter, limit, now):
    cutoff = now - WINDOW
    counter.failures = [value for value in counter.failures if datetime.fromisoformat(value) > cutoff]
    counter.failures.append(now.isoformat())
    counter.expires_at = now + WINDOW
    counter.save(update_fields=["failures", "expires_at"])
    return blocking_until(counter, limit, now)


def check_attempt(request, email, password, origin):
    source = locked_counter(counter_key("origin", origin))
    blocked = blocking_until(source, ORIGIN_LIMIT, timezone.now())
    if blocked is not None:
        return None, blocked

    identity = locked_counter(counter_key("identity-origin", f"{origin}\0{UserManager.normalize_email(email)}"))
    blocked = blocking_until(identity, IDENTITY_LIMIT, timezone.now())
    if blocked is not None:
        return None, blocked

    user = authenticate(request, email=email, password=password)
    now = timezone.now()
    if user is not None:
        identity.failures = []
        identity.expires_at = now
        identity.save(update_fields=["failures", "expires_at"])
        return user, None

    deadlines = (record_failure(source, ORIGIN_LIMIT, now), record_failure(identity, IDENTITY_LIMIT, now))
    return None, max((deadline for deadline in deadlines if deadline is not None), default=None)


def authenticate_with_limit(request, *, email, password):
    origin = request_origin(request)
    with transaction.atomic():
        user, blocked = check_attempt(request, email, password, origin)
    if blocked is not None:
        # Enviar el error después del commit para conservar el intento que alcanza el límite.
        raise Throttled(wait=max(1, ceil((blocked - timezone.now()).total_seconds())))
    return user
