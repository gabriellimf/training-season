"""Refuse every request without a valid session cookie, except the login itself."""

from collections.abc import Awaitable, Callable

from fastapi import Request, Response
from fastapi.responses import RedirectResponse

from training_season.web_responses import error_response, is_api_path
from training_season.web_session import SESSION_COOKIE
from training_season.web_settings import web_context

LOGIN_PAGE_PATH = "/login.html"
LOGIN_API_PATH = "/api/login"
PUBLIC_PATHS = frozenset(
    {
        LOGIN_PAGE_PATH,
        LOGIN_API_PATH,
        "/login.js",
        "/api.js",
        "/constants.js",
        "/login.css",
        "/base.css",
        "/tokens.css",
    }
)
SIGNED_OUT_TEXT = "Entre com a senha para continuar."


def _has_session(request: Request) -> bool:
    context = web_context(request)
    token = request.cookies.get(SESSION_COOKIE, "")
    return context.sessions.is_valid(token, context.settings.setup.clock())


async def require_session(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """
    Send a page request to the login page, and answer any other one with 401.

    Used as `app.middleware("http")(require_session)`
    """
    path = request.url.path
    if path in PUBLIC_PATHS or _has_session(request):
        return await call_next(request)
    if request.method in {"GET", "HEAD"} and not is_api_path(path):
        return RedirectResponse(LOGIN_PAGE_PATH, status_code=303)
    return error_response(401, "signed_out", SIGNED_OUT_TEXT)
