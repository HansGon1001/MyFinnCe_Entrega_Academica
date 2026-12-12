from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier, Lock
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from rest_framework.exceptions import Throttled

from apps.users import login_limits as limits
from config.api import ApiError


START = datetime(2026, 12, 9, 20, tzinfo=timezone.utc)


def new_counter():
    return SimpleNamespace(failures=[], expires_at=START, save=Mock())


@pytest.fixture
def limit_fixture(monkeypatch):
    fake_clock = SimpleNamespace(now=START)
    monkeypatch.setattr(limits.timezone, "now", lambda: fake_clock.now)
    counters = {}
    monkeypatch.setattr(limits, "locked_counter", lambda key: counters.setdefault(key, new_counter()))
    auth = Mock(return_value=None)
    monkeypatch.setattr(limits, "authenticate", auth)
    mutex = Lock()
    monkeypatch.setattr(limits.transaction, "atomic", lambda: mutex)
    return fake_clock, counters, auth


def attempt(email="alice@example.invalid", peer="192.0.2.1"):
    request = SimpleNamespace(META={"REMOTE_ADDR": peer})
    return limits.authenticate_with_limit(request, email=email, password="ficticia")


def test_concurrent_failures_admit_four_and_block_at_five(limit_fixture):
    _, counters, auth = limit_fixture
    barrier = Barrier(8, timeout=5)

    def attempt_at_once(index):
        barrier.wait()
        try:
            attempt("ALICE@example.invalid" if index % 2 else "alice@example.invalid")
            return 401
        except Throttled as error:
            assert error.wait == 300
            return 429

    with ThreadPoolExecutor(max_workers=8) as pool:
        statuses = list(pool.map(attempt_at_once, range(8)))
    assert statuses.count(401) == statuses.count(429) == 4
    assert auth.call_count == 5
    assert sorted(len(counter.failures) for counter in counters.values()) == [5, 5]


def test_rolling_window_and_exact_expiry(limit_fixture):
    clock, _, auth = limit_fixture
    for offset in (0, 240, 250, 260, 300):
        clock.now = START + timedelta(seconds=offset)
        assert attempt() is None
    clock.now += timedelta(seconds=1)
    with pytest.raises(Throttled) as blocked:
        attempt()
    assert blocked.value.wait == 300
    clock.now += timedelta(seconds=299)
    with pytest.raises(Throttled) as waiting:
        attempt()
    assert waiting.value.wait == 1
    clock.now += timedelta(seconds=1)
    assert attempt() is None
    assert auth.call_count == 7


def test_success_only_resets_matching_identity_and_origin(limit_fixture):
    _, counters, auth = limit_fixture
    attempt()
    attempt(peer="192.0.2.2")
    auth.return_value = object()
    assert attempt() is auth.return_value
    assert sorted(len(counter.failures) for counter in counters.values()) == [0, 1, 1, 1]


def test_origin_quota_spans_identities_and_keeps_other_origins_available(limit_fixture):
    _, _, auth = limit_fixture
    for index in range(limits.ORIGIN_LIMIT - 1):
        assert attempt(f"demo{index}@example.invalid") is None
    for email in ("last@example.invalid", "another@example.invalid"):
        with pytest.raises(Throttled):
            attempt(email)
    assert auth.call_count == limits.ORIGIN_LIMIT
    assert attempt(peer="192.0.2.2") is None


def test_origin_uses_only_trusted_single_hop_header(settings):
    settings.LOGIN_TRUSTED_PROXIES = ("192.0.2.10",)
    request = SimpleNamespace(META={"REMOTE_ADDR": "::ffff:192.0.2.20", "HTTP_X_FORWARDED_FOR": "198.51.100.4"})
    assert limits.request_origin(request) == "192.0.2.20"
    request.META["REMOTE_ADDR"] = "192.0.2.10"
    assert limits.request_origin(request) == "198.51.100.4"
    request.META["HTTP_X_FORWARDED_FOR"] = "198.51.100.4, 198.51.100.5"
    with pytest.raises(ApiError, match="origen"):
        limits.request_origin(request)


def test_counter_uses_row_lock_and_non_identifying_key(monkeypatch):
    locked = Mock()
    counter = new_counter()
    locked.get_or_create.return_value = (counter, False)
    monkeypatch.setattr(limits.LoginAttempt.objects, "select_for_update", lambda: locked)
    key = limits.counter_key("identity-origin", "192.0.2.1\0alice@example.invalid")
    assert len(key) == 64 and "alice" not in key
    assert limits.locked_counter(key) is counter
    locked.get_or_create.assert_called_once_with(key=key, defaults={"expires_at": limits.timezone.now})
