"""The login route and the session guard in front of every other route."""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import TYPE_CHECKING

import pytest
from fastapi.testclient import TestClient

from training_season.web_app import create_app
from training_season.web_password_gate import ATTEMPT_WINDOW, MAX_WRONG_ATTEMPTS
from training_season.web_responses import INVALID_REQUEST_TEXT
from training_season.web_session import SESSION_COOKIE, SESSION_LIFETIME
from training_season.web_session_guard import PUBLIC_PATHS, SIGNED_OUT_TEXT
from training_season.web_settings import (
    WebConfigurationError,
    WebDependencies,
    app_password_from_environment,
    load_web_settings,
)
from web_fakes import (
    PLACEHOLDER_PAGE,
    TEST_PASSWORD,
    FixedClock,
    RecordingAdapterFactory,
    build_web_app,
    signed_in_client,
    web_environ,
)

if TYPE_CHECKING:
    from pathlib import Path

    from fastapi import FastAPI
    from httpx2 import Response

_HTTPS = "https://testserver"
_SIGNED_OUT_BODY = {"status": "signed_out", "message": SIGNED_OUT_TEXT}
_WRONG_PASSWORD = "senha-secreta-errada"  # noqa: S105


def _browser(app: FastAPI) -> TestClient:
    return TestClient(app, base_url=_HTTPS, follow_redirects=False)


def _log_in(client: TestClient, password: str = TEST_PASSWORD) -> Response:
    return client.post("/api/login", json={"password": password})


def _api_routes(app: FastAPI) -> list[tuple[str, str]]:
    return [
        (method.upper(), path)
        for path, operations in app.openapi()["paths"].items()
        for method in operations
    ]


def test_the_right_password_opens_the_page_and_the_api(tmp_path: Path) -> None:
    with _browser(build_web_app(tmp_path)) as client:
        login = _log_in(client)
        state = client.get("/api/state")
        page = client.get("/")

    assert (login.status_code, login.json()) == (200, {"status": "signed_in"})
    assert state.status_code == 200
    assert (page.status_code, page.text) == (200, PLACEHOLDER_PAGE)


def test_the_session_cookie_has_the_safe_attributes(tmp_path: Path) -> None:
    with _browser(build_web_app(tmp_path)) as client:
        header = _log_in(client).headers["set-cookie"]

    name_and_token, *attributes = header.split("; ")
    assert name_and_token.startswith(f"{SESSION_COOKIE}=")
    assert {attribute.lower() for attribute in attributes} == {
        "httponly",
        "secure",
        "samesite=lax",
        "path=/",
        f"max-age={int(SESSION_LIFETIME.total_seconds())}",
    }


def test_a_wrong_password_gives_no_cookie_and_is_never_logged(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    with _browser(build_web_app(tmp_path)) as client:
        login = _log_in(client, _WRONG_PASSWORD)
        state = client.get("/api/state")

    assert login.status_code == 401
    assert login.json() == {"status": "wrong_password", "message": "Senha incorreta."}
    assert "set-cookie" not in login.headers
    assert state.status_code == 401
    assert "login refused: wrong_password" in caplog.text
    assert _WRONG_PASSWORD not in caplog.text + login.text


def test_wrong_passwords_are_rate_limited(tmp_path: Path) -> None:
    clock = FixedClock()
    with _browser(build_web_app(tmp_path, clock=clock)) as client:
        wrong = [_log_in(client, _WRONG_PASSWORD) for _ in range(MAX_WRONG_ATTEMPTS)]
        limited = _log_in(client)
        clock.moment += ATTEMPT_WINDOW
        after = _log_in(client)

    assert {response.status_code for response in wrong} == {401}
    assert limited.status_code == 429
    assert limited.json() == {
        "status": "rate_limited",
        "message": "Muitas tentativas. Tente de novo em 15 min.",
    }
    assert limited.headers["retry-after"] == "900"
    assert "set-cookie" not in limited.headers
    assert after.status_code == 200


def test_the_limit_does_not_end_an_open_session(tmp_path: Path) -> None:
    app = build_web_app(tmp_path)
    with _browser(app) as stranger:
        for _ in range(MAX_WRONG_ATTEMPTS + 1):
            _log_in(stranger, _WRONG_PASSWORD)

    with signed_in_client(app) as client:
        assert client.get("/api/state").status_code == 200


def test_every_api_route_except_the_login_needs_the_cookie(tmp_path: Path) -> None:
    app = build_web_app(tmp_path)
    routes = [route for route in _api_routes(app) if route[1] != "/api/login"]

    with _browser(app) as client:
        responses = {
            route: client.request(*route, json=None if route[0] == "GET" else {})
            for route in routes
        }

    assert len(routes) >= 13
    for route, response in responses.items():
        assert response.status_code == 401, route
        assert response.json() == _SIGNED_OUT_BODY, route
        assert response.headers["cache-control"] == "no-store", route


@pytest.mark.parametrize("path", ["/", "/index.html", "/chat.js", "/missing", "//"])
def test_a_page_without_the_cookie_goes_to_the_login(tmp_path: Path, path: str) -> None:
    with _browser(build_web_app(tmp_path)) as client:
        response = client.get(f"{_HTTPS}{path}")

    assert response.status_code == 303
    assert response.headers["location"] == "/login.html"


def test_an_unknown_api_path_without_the_cookie_gives_401(tmp_path: Path) -> None:
    with _browser(build_web_app(tmp_path)) as client:
        response = client.get("/api/unknown")

    assert (response.status_code, response.json()) == (401, _SIGNED_OUT_BODY)


def test_the_login_files_need_no_cookie(tmp_path: Path) -> None:
    dependencies = WebDependencies(
        environ=web_environ(tmp_path), adapter_factory=RecordingAdapterFactory()
    )
    files = PUBLIC_PATHS - {"/api/login"}

    with _browser(create_app(dependencies)) as client:
        statuses = {path: client.get(path).status_code for path in files}

    assert statuses == dict.fromkeys(files, 200)


def test_an_expired_or_forged_cookie_is_refused(tmp_path: Path) -> None:
    clock = FixedClock()
    app = build_web_app(tmp_path, clock=clock)
    with signed_in_client(app) as client:
        clock.moment += SESSION_LIFETIME - timedelta(seconds=1)
        before = client.get("/api/state")
        clock.moment += timedelta(seconds=1)
        expired = client.get("/api/state")
    with TestClient(app, cookies={SESSION_COOKIE: "9999999999.00"}) as client:
        forged = client.get("/api/state")

    assert before.status_code == 200
    assert (expired.status_code, forged.status_code) == (401, 401)


@pytest.mark.parametrize(
    "content",
    [b"{}", b'{"password": 1}', b'{"password": "\\ud800"}', b'"senha"'],
    ids=["missing", "number", "surrogate", "string"],
)
def test_a_bad_login_body_gives_422(tmp_path: Path, content: bytes) -> None:
    with _browser(build_web_app(tmp_path)) as client:
        response = client.post(
            "/api/login", content=content, headers={"Content-Type": "application/json"}
        )

    assert response.status_code == 422
    assert response.json() == {"status": "invalid", "message": INVALID_REQUEST_TEXT}


def test_a_login_from_a_foreign_page_is_refused(tmp_path: Path) -> None:
    with _browser(build_web_app(tmp_path)) as client:
        response = client.post(
            "/api/login",
            json={"password": TEST_PASSWORD},
            headers={"Origin": "https://attacker.example"},
        )

    assert response.status_code == 403


@pytest.mark.parametrize("environ", [{}, {"APP_PASSWORD": "  "}])
def test_a_missing_password_stops_the_server(environ: dict[str, str]) -> None:
    with pytest.raises(WebConfigurationError, match="APP_PASSWORD must be set"):
        app_password_from_environment(environ)


def test_the_password_keeps_its_spaces() -> None:
    assert app_password_from_environment({"APP_PASSWORD": " a b "}) == " a b "


def test_the_settings_repr_hides_the_password(tmp_path: Path) -> None:
    settings = load_web_settings(WebDependencies(web_environ(tmp_path)))

    assert settings.app_password == TEST_PASSWORD
    assert TEST_PASSWORD not in repr(settings)
