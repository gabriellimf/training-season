"""The signed session token of the one user. The server stores no session."""

import hashlib
import hmac
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Self

SESSION_COOKIE = "training_season_session"
SESSION_LIFETIME = timedelta(days=30)

_KEY_SALT = b"training-season session key"


@dataclass(frozen=True, slots=True)
class SessionSigner:
    """Signs and checks `<expiry>.<signature>` tokens with a key from the password."""

    _key: bytes = field(repr=False)

    @classmethod
    def from_password(cls, password: str) -> Self:
        """
        Derive the key, so a restart keeps the sessions and a new password ends them.

        scrypt is slow on purpose: a stolen token must not give a fast way to
        guess the password offline.
        Used as `signer = SessionSigner.from_password(settings.app_password)`
        """
        key = hashlib.scrypt(password.encode(), salt=_KEY_SALT, n=2**14, r=8, p=1)
        return cls(key)

    def _signature(self, expires: str) -> str:
        return hmac.new(self._key, expires.encode(), hashlib.sha256).hexdigest()

    def issue(self, now: datetime) -> str:
        """
        Return a token that is valid for `SESSION_LIFETIME`.

        Used as `token = signer.issue(clock())`
        """
        expires = str(int((now + SESSION_LIFETIME).timestamp()))
        return f"{expires}.{self._signature(expires)}"

    def is_valid(self, token: str, now: datetime) -> bool:
        """
        Tell if this key signed the token and the token has not ended.

        Used as `signer.is_valid(request.cookies.get(SESSION_COOKIE, ""), clock())`
        """
        expires, _, signature = token.partition(".")
        expected = self._signature(expires)
        if not hmac.compare_digest(signature.encode(), expected.encode()):
            return False
        return now.timestamp() < int(expires)
