"""The signed session token: who made it, when it ends, and what breaks it."""

from __future__ import annotations

from datetime import timedelta

import pytest

from training_season.web_session import SESSION_LIFETIME, SessionSigner
from web_fakes import NOW

_PASSWORD = "senha-de-teste"  # noqa: S105


def test_an_issued_token_is_valid_until_its_lifetime_ends() -> None:
    signer = SessionSigner.from_password(_PASSWORD)
    token = signer.issue(NOW)

    assert signer.is_valid(token, NOW)
    assert signer.is_valid(token, NOW + SESSION_LIFETIME - timedelta(seconds=1))
    assert not signer.is_valid(token, NOW + SESSION_LIFETIME)


def test_a_token_survives_a_restart_with_the_same_password() -> None:
    token = SessionSigner.from_password(_PASSWORD).issue(NOW)

    assert SessionSigner.from_password(_PASSWORD).is_valid(token, NOW)


def test_a_new_password_ends_every_session() -> None:
    token = SessionSigner.from_password(_PASSWORD).issue(NOW)

    assert not SessionSigner.from_password("outra-senha").is_valid(token, NOW)


def test_a_later_expiry_with_the_old_signature_is_refused() -> None:
    signer = SessionSigner.from_password(_PASSWORD)
    expires, signature = signer.issue(NOW).split(".")

    assert not signer.is_valid(f"{int(expires) + 1}.{signature}", NOW)


@pytest.mark.parametrize("token", ["", ".", "abc", "9999999999", "9999999999.", "é.é"])
def test_a_malformed_token_is_refused(token: str) -> None:
    assert not SessionSigner.from_password(_PASSWORD).is_valid(token, NOW)


def test_the_signer_repr_hides_the_key() -> None:
    signer = SessionSigner.from_password(_PASSWORD)

    assert repr(signer) == "SessionSigner()"
