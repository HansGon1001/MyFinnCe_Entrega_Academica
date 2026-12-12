from datetime import timedelta

from django.contrib.auth import SESSION_KEY
from django.utils import timezone
from rest_framework.authentication import SessionAuthentication
from rest_framework.exceptions import PermissionDenied

from config.api import ApiError


IDLE_LIMIT = timedelta(minutes=60)
ABSOLUTE_LIMIT = timedelta(hours=8)
STARTED_AT = "started_at"
ACTIVE_AT = "active_at"


def start_session(request):
    now = timezone.now()
    request.session[STARTED_AT] = request.session[ACTIVE_AT] = now.timestamp()
    request.session.set_expiry(now + ABSOLUTE_LIMIT)


def session_expired(session, now):
    started = session.get(STARTED_AT)
    active = session.get(ACTIVE_AT)
    return (
        not isinstance(started, (int, float))
        or not isinstance(active, (int, float))
        or not started <= active <= now
        or now - started >= ABSOLUTE_LIMIT.total_seconds()
        or now - active >= IDLE_LIMIT.total_seconds()
    )


class ExpiringSessionAuthentication(SessionAuthentication):
    def authenticate_header(self, request):
        return "Session"

    def enforce_csrf(self, request):
        try:
            super().enforce_csrf(request)
        except PermissionDenied:
            raise ApiError(403, "csrf_failed", "La verificación CSRF falló.") from None

    def authenticate(self, request):
        session = request.session
        if SESSION_KEY not in session:
            return None
        now = timezone.now().timestamp()
        if session_expired(session, now) or not request._request.user.is_active:
            session.flush()
            return None
        result = super().authenticate(request)
        # Polling GETs omit the activity signal. Writes have already passed CSRF.
        if result and (
            request.method in {"POST", "PATCH"}
            or request.method == "GET" and request.headers.get("X-MyFinnCe-Activity") == "1"
        ):
            session[ACTIVE_AT] = now
        return result
