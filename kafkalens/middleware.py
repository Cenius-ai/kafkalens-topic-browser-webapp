"""Request guards: session loading, the auth wall, CSRF origin checks, headers.

One middleware covers both audiences: HTML routes redirect a signed-out visitor to
``/login`` (carrying the originally requested path), API routes answer 401 JSON.
Security headers go on every response from the companion response middleware.
"""

from __future__ import annotations

import logging
from urllib.parse import quote, urlparse

from sanic import Sanic
from sanic.response import json as json_response
from sanic.response import redirect

from . import repositories
from .db import iso, utc_now

log = logging.getLogger("kafkalens")

PUBLIC_PATHS = frozenset(
    {"/", "/login", "/health", "/favicon.ico", "/api/auth/login", "/api/auth/session", "/api/auth/logout"}
)
PUBLIC_PREFIXES = ("/static/",)
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})

CONTENT_SECURITY_POLICY = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self'; "
    "img-src 'self' data:; "
    "font-src 'self'; "
    "connect-src 'self'; "
    "form-action 'self'; "
    "frame-ancestors 'none'; "
    "base-uri 'none'; "
    "object-src 'none'"
)


def safe_next(target: str | None, fallback: str = "/dashboard") -> str:
    """Only allow same-site relative paths as a post-login destination."""
    if not target or not target.startswith("/") or target.startswith("//"):
        return fallback
    if "\\" in target:
        return fallback
    return target


def request_path_with_query(request) -> str:
    query = request.query_string
    return f"{request.path}?{query}" if query else request.path


def is_public(path: str) -> bool:
    return path in PUBLIC_PATHS or path.startswith(PUBLIC_PREFIXES)


def same_origin(request) -> bool:
    """Reject cross-site state-changing requests (CSRF defence for cookie auth)."""
    origin = request.headers.get("origin")
    if origin:
        parsed = urlparse(origin)
        return parsed.netloc == request.host
    site = request.headers.get("sec-fetch-site")
    if site and site not in {"same-origin", "none"}:
        return False
    return True


async def load_current_user(request) -> dict | None:
    token = request.cookies.get(request.app.ctx.settings.cookie_name)
    if not token:
        return None
    return await repositories.fetch_session_user(request.app.ctx.db, token, iso(utc_now()))


def install_middleware(app: Sanic) -> None:
    @app.middleware("request")
    async def authenticate_and_guard(request):
        request.ctx.user = await load_current_user(request)
        request.ctx.had_session_cookie = bool(
            request.cookies.get(request.app.ctx.settings.cookie_name)
        )
        path = request.path
        if is_public(path):
            return None
        if request.ctx.user is None:
            if path.startswith("/api/"):
                return json_response(
                    {
                        "error": "authentication_required",
                        "message": "Your session has expired. Sign in again to continue.",
                    },
                    status=401,
                )
            target = f"/login?next={quote(request_path_with_query(request))}"
            if request.ctx.had_session_cookie:
                target += "&expired=1"
            return redirect(target)
        if request.method not in SAFE_METHODS and not same_origin(request):
            log.warning("blocked cross-origin %s %s", request.method, path)
            return json_response(
                {"error": "forbidden", "message": "This request did not come from the app."},
                status=403,
            )
        return None

    @app.middleware("response")
    async def security_headers(request, response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Content-Security-Policy", CONTENT_SECURITY_POLICY)
        response.headers.setdefault("Permissions-Policy", "geolocation=(), microphone=(), camera=()")
        return response
