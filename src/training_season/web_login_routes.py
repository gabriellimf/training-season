"""`POST /api/login`: trade the password for the session cookie."""

import logging
import math

from fastapi import APIRouter, Response
from fastapi.responses import JSONResponse

from training_season.web_password_gate import PasswordCheck
from training_season.web_responses import error_response
from training_season.web_schemas import LoginBody, LoginView
from training_season.web_session import SESSION_COOKIE, SESSION_LIFETIME
from training_season.web_settings import WebContext, WebContextParam

WRONG_PASSWORD_TEXT = "Senha incorreta."  # noqa: S105

_LOGGER = logging.getLogger(__name__)

login_router = APIRouter(prefix="/api")


def _refused_login(check: PasswordCheck) -> JSONResponse:
    if check.status != "rate_limited":
        return error_response(401, "wrong_password", WRONG_PASSWORD_TEXT)
    minutes = math.ceil(check.retry_after_seconds / 60)
    message = f"Muitas tentativas. Tente de novo em {minutes} min."
    response = error_response(429, "rate_limited", message)
    response.headers["Retry-After"] = str(check.retry_after_seconds)
    return response


def _set_session_cookie(response: Response, context: WebContext) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        context.sessions.issue(context.settings.setup.clock()),
        max_age=int(SESSION_LIFETIME.total_seconds()),
        path="/",
        secure=True,
        httponly=True,
        samesite="lax",
    )


@login_router.post("/login", response_model=LoginView)
def log_in(
    body: LoginBody, response: Response, context: WebContextParam
) -> LoginView | JSONResponse:
    check = context.password_gate.check(body.password)
    if check.status != "accepted":
        _LOGGER.warning("login refused: %s", check.status)
        return _refused_login(check)
    _set_session_cookie(response, context)
    return LoginView(status="signed_in")
