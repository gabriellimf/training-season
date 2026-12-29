"""The password check and its limit on wrong attempts."""

from __future__ import annotations

from datetime import timedelta

from training_season.web_password_gate import (
    ATTEMPT_WINDOW,
    MAX_WRONG_ATTEMPTS,
    PasswordCheck,
    PasswordGate,
)
from web_fakes import FixedClock

_PASSWORD = "sênha-de-teste"  # noqa: S105
_WINDOW_SECONDS = int(ATTEMPT_WINDOW.total_seconds())


def _gate_after_wrong_attempts(clock: FixedClock, count: int) -> PasswordGate:
    gate = PasswordGate(_PASSWORD, clock)
    for _ in range(count):
        assert gate.check("errada") == PasswordCheck("wrong_password")
    return gate


def test_only_the_exact_password_is_accepted() -> None:
    gate = PasswordGate(_PASSWORD, FixedClock())

    assert gate.check(_PASSWORD) == PasswordCheck("accepted")
    assert gate.check(f"{_PASSWORD} ") == PasswordCheck("wrong_password")
    assert gate.check(_PASSWORD[:-1]) == PasswordCheck("wrong_password")
    assert gate.check("") == PasswordCheck("wrong_password")


def test_the_right_password_is_also_refused_while_limited() -> None:
    gate = _gate_after_wrong_attempts(FixedClock(), MAX_WRONG_ATTEMPTS)

    assert gate.check(_PASSWORD) == PasswordCheck("rate_limited", _WINDOW_SECONDS)


def test_the_limit_ends_when_the_oldest_wrong_attempt_leaves_the_window() -> None:
    clock = FixedClock()
    gate = _gate_after_wrong_attempts(clock, MAX_WRONG_ATTEMPTS)

    clock.moment += ATTEMPT_WINDOW - timedelta(seconds=1)
    assert gate.check(_PASSWORD) == PasswordCheck("rate_limited", 1)
    clock.moment += timedelta(seconds=1)
    assert gate.check(_PASSWORD) == PasswordCheck("accepted")


def test_attempts_while_limited_do_not_extend_the_limit() -> None:
    clock = FixedClock()
    gate = _gate_after_wrong_attempts(clock, MAX_WRONG_ATTEMPTS)

    clock.moment += ATTEMPT_WINDOW / 2
    gate.check("errada")
    clock.moment += ATTEMPT_WINDOW / 2

    assert gate.check(_PASSWORD) == PasswordCheck("accepted")


def test_the_right_password_clears_the_wrong_attempts() -> None:
    gate = _gate_after_wrong_attempts(FixedClock(), MAX_WRONG_ATTEMPTS - 1)

    assert gate.check(_PASSWORD) == PasswordCheck("accepted")
    assert gate.check("errada") == PasswordCheck("wrong_password")
    assert gate.check(_PASSWORD) == PasswordCheck("accepted")
