"""Shared request helpers: payload parsing and input validation."""

from __future__ import annotations

import json
import re

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")
TOPIC_NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$")

INVALID_CREDENTIALS = "Email or password is incorrect."


async def read_payload(request) -> dict[str, str]:
    """Read a JSON or form body as a flat ``{name: value}`` dict."""
    content_type = (request.content_type or "").lower()
    raw = request.body or b""

    if "json" in content_type or (raw[:1] in (b"{", b"[")):
        try:
            parsed = json.loads(raw or b"{}")
        except (ValueError, UnicodeDecodeError):
            return {}
        if isinstance(parsed, dict):
            return {key: "" if value is None else str(value) for key, value in parsed.items()}
        return {}

    try:
        form = request.form
    except Exception:  # pragma: no cover - malformed body
        return {}
    return {key: form.get(key, "") for key in form.keys()}


def validate_credentials(identifier: str, password: str) -> tuple[dict[str, str], str]:
    """Return ``(field_errors, message)`` for a sign-in attempt."""
    errors: dict[str, str] = {}
    if not identifier:
        errors["email"] = "Email is required."
    elif "@" in identifier and not EMAIL_PATTERN.match(identifier):
        errors["email"] = "Enter a valid email address."
    if not password:
        errors["password"] = "Password is required."
    message = "Check the highlighted fields and try again." if errors else ""
    return errors, message


def public_user(user: dict) -> dict:
    """Strip credential material before a user object leaves the server."""
    return {
        "id": user["id"],
        "email": user["email"],
        "username": user.get("username", ""),
        "display_name": user["display_name"],
    }
