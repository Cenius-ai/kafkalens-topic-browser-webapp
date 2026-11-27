"""Sign-in, sign-out and session inspection.

The same credential check backs both the JSON API (used by ``login.js``) and the
plain form POST to ``/login`` so the app still signs in with JavaScript disabled.
"""

from __future__ import annotations

import logging
from datetime import timedelta

from sanic.response import json as json_response
from sanic.response import redirect

from .. import auth, repositories
from ..db import iso, utc_now
from ..middleware import safe_next
from ..ratelimit import IDENTIFIER_LIMITER, IP_LIMITER
from ..render import render_html
from ._helpers import INVALID_CREDENTIALS, public_user, read_payload, validate_credentials

log = logging.getLogger("kafkalens")


def _client_ip(request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return getattr(request.ctx, "remote_ip", None) or (request.remote_addr or "unknown")


async def _authenticate(request, identifier: str, password: str) -> dict | None:
    """Verify an identifier/password pair; always burns one PBKDF2 round."""
    user = await repositories.get_user_by_identifier(request.app.ctx.db, identifier)
    if user is None:
        auth.verify_password(password, *auth.dummy_credentials())
        return None
    if not auth.verify_password(password, user["password_hash"], user["password_salt"]):
        return None
    return user


def _start_session(request, user: dict) -> tuple[str, str]:
    """Create a session row and return ``(token, expires_iso)``."""
    token = auth.new_session_token()
    expires_at = utc_now() + timedelta(seconds=request.app.ctx.settings.session_seconds)
    return token, iso(expires_at)


async def _issue_session(request, response, user: dict):
    settings = request.app.ctx.settings
    token, expires_at = _start_session(request, user)
    await repositories.create_session(
        request.app.ctx.db, token, int(user["id"]), iso(utc_now()), expires_at
    )
    response.add_cookie(
        settings.cookie_name,
        token,
        max_age=settings.session_seconds,
        path="/",
        httponly=True,
        samesite="Lax",
        secure=settings.cookie_secure,
    )
    return response


def _over_limit(request, identifier: str) -> tuple[bool, int]:
    """Inspect both windows; nothing is recorded until a sign-in actually fails."""
    ip_blocked, ip_retry = IP_LIMITER.check(f"ip:{_client_ip(request)}")
    if ip_blocked:
        return True, ip_retry
    return IDENTIFIER_LIMITER.check(f"user:{identifier.lower()}")


def _record_failure(request, identifier: str) -> None:
    IP_LIMITER.record(f"ip:{_client_ip(request)}")
    IDENTIFIER_LIMITER.record(f"user:{identifier.lower()}")


def register(app) -> None:
    @app.get("/login")
    async def login_page(request):
        if getattr(request.ctx, "user", None) is not None:
            return redirect(safe_next(request.args.get("next")))
        return render_html(
            request,
            "login.html",
            title="Sign in",
            active="login",
            next_path=safe_next(request.args.get("next")),
            email_value="",
            field_errors={},
            form_message="",
            notice="Your session expired. Sign in again to continue."
            if request.args.get("expired")
            else "",
        )

    @app.post("/login")
    async def login_form(request):
        payload = await read_payload(request)
        identifier = (payload.get("email") or "").strip()
        password = payload.get("password") or ""
        next_path = safe_next(payload.get("next") or request.args.get("next"))
        errors, message = validate_credentials(identifier, password)
        if errors:
            return render_html(
                request,
                "login.html",
                status=400,
                title="Sign in",
                active="login",
                next_path=next_path,
                email_value=identifier,
                field_errors=errors,
                form_message=message,
                notice="",
            )

        limited, retry_after = _over_limit(request, identifier)
        if limited:
            response = render_html(
                request,
                "login.html",
                status=429,
                title="Sign in",
                active="login",
                next_path=next_path,
                email_value=identifier,
                field_errors={},
                form_message="Too many attempts. Wait a moment and try again.",
                notice="",
            )
            response.headers["Retry-After"] = str(retry_after)
            return response

        user = await _authenticate(request, identifier, password)
        if user is None:
            _record_failure(request, identifier)
            return render_html(
                request,
                "login.html",
                status=401,
                title="Sign in",
                active="login",
                next_path=next_path,
                email_value=identifier,
                field_errors={},
                form_message=INVALID_CREDENTIALS,
                notice="",
            )

        IDENTIFIER_LIMITER.reset(f"user:{identifier.lower()}")
        log.info("signed in: %s", user["email"])
        response = redirect(next_path, status=303)
        return await _issue_session(request, response, user)

    @app.post("/api/auth/login")
    async def api_login(request):
        payload = await read_payload(request)
        identifier = (payload.get("email") or payload.get("identifier") or "").strip()
        password = payload.get("password") or ""
        next_path = safe_next(payload.get("next") or request.args.get("next"))

        errors, message = validate_credentials(identifier, password)
        if errors:
            return json_response(
                {"error": "validation_failed", "message": message, "field_errors": errors},
                status=400,
            )

        limited, retry_after = _over_limit(request, identifier)
        if limited:
            response = json_response(
                {
                    "error": "rate_limited",
                    "message": "Too many sign-in attempts. Wait a moment and try again.",
                },
                status=429,
            )
            response.headers["Retry-After"] = str(retry_after)
            return response

        user = await _authenticate(request, identifier, password)
        if user is None:
            _record_failure(request, identifier)
            return json_response(
                {"error": "invalid_credentials", "message": INVALID_CREDENTIALS}, status=401
            )

        IDENTIFIER_LIMITER.reset(f"user:{identifier.lower()}")
        log.info("signed in via API: %s", user["email"])
        response = json_response({"user": public_user(user), "redirect": next_path})
        return await _issue_session(request, response, user)

    @app.get("/api/auth/session")
    async def api_session(request):
        user = getattr(request.ctx, "user", None)
        if user is None:
            return json_response(
                {"error": "authentication_required", "message": "No active session."}, status=401
            )
        return json_response({"user": public_user(user)})

    @app.post("/api/auth/logout")
    async def api_logout(request):
        settings = request.app.ctx.settings
        token = request.cookies.get(settings.cookie_name)
        if token:
            await repositories.delete_session(request.app.ctx.db, token)
        response = json_response({"message": "Signed out."})
        response.delete_cookie(settings.cookie_name, path="/")
        return response

    @app.post("/logout")
    async def logout_form(request):
        settings = request.app.ctx.settings
        token = request.cookies.get(settings.cookie_name)
        if token:
            await repositories.delete_session(request.app.ctx.db, token)
        response = redirect("/login")
        response.delete_cookie(settings.cookie_name, path="/")
        return response
