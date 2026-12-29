"""The login password check, limited to a few wrong attempts per time window."""

import hashlib
import hmac
import math
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

MAX_WRONG_ATTEMPTS = 5
ATTEMPT_WINDOW = timedelta(minutes=15)

type PasswordCheckStatus = Literal["accepted", "wrong_password", "rate_limited"]


@dataclass(frozen=True, slots=True)
class PasswordCheck:
    """The outcome of one attempt; the wait is set only when it is limited."""

    status: PasswordCheckStatus
    retry_after_seconds: int = 0


def _digest(password: str) -> bytes:
    # Digests have one length, so the comparison time does not show the length.
    return hashlib.sha256(password.encode()).digest()


class PasswordGate:
    """
    Compares passwords in constant time and counts the wrong ones in memory.

    The count is for all clients together: behind a proxy every request has the
    proxy address, and a forwarded address can be forged.
    Used as `check = PasswordGate(password, clock).check(body.password)`
    """

    def __init__(self, password: str, clock: Callable[[], datetime]) -> None:
        self._expected = _digest(password)
        self._clock = clock
        self._wrong_attempts: list[datetime] = []
        self._lock = threading.Lock()

    def check(self, candidate: str) -> PasswordCheck:
        """
        Check one password. While limited, the right password is refused too.

        Used as `gate.check("senha").status` -> `"wrong_password"`
        """
        with self._lock:
            now = self._clock()
            self._forget_old_attempts(now)
            if len(self._wrong_attempts) >= MAX_WRONG_ATTEMPTS:
                return PasswordCheck("rate_limited", self._seconds_to_wait(now))
            if not hmac.compare_digest(_digest(candidate), self._expected):
                self._wrong_attempts.append(now)
                return PasswordCheck("wrong_password")
            self._wrong_attempts.clear()
            return PasswordCheck("accepted")

    def _forget_old_attempts(self, now: datetime) -> None:
        self._wrong_attempts = [
            moment for moment in self._wrong_attempts if now - moment < ATTEMPT_WINDOW
        ]

    def _seconds_to_wait(self, now: datetime) -> int:
        end = self._wrong_attempts[0] + ATTEMPT_WINDOW
        return math.ceil((end - now).total_seconds())
