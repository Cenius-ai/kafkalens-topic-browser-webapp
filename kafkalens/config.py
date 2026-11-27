"""Runtime configuration for Kafkalens.

Every value is read from the environment with a working default so a fresh clone
boots with no ``.env`` present. Nothing here requires manual setup.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "kafkalens.db"


def _resolve_db_path() -> Path:
    """Resolve the SQLite file from KAFKALENS_DB or DATABASE_URL.

    Accepts a plain filesystem path, a ``sqlite:///relative/path.db`` URL or a
    ``file:`` DSN; anything else falls back to the project-local default so the
    app never depends on an external database server.
    """
    raw = (os.environ.get("KAFKALENS_DB") or os.environ.get("DATABASE_URL") or "").strip()
    if not raw:
        return DEFAULT_DB_PATH
    if raw.startswith("sqlite:///"):
        raw = raw[len("sqlite:///") :]
    elif raw.startswith("sqlite:"):
        raw = raw[len("sqlite:") :]
    if raw.startswith("file:"):
        raw = raw[len("file:") :]
    raw = raw.split("?", 1)[0]
    if not raw:
        return DEFAULT_DB_PATH
    path = Path(raw).expanduser()
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    return path


@dataclass(frozen=True)
class Settings:
    """Immutable runtime settings resolved once at startup."""

    db_path: Path
    host: str
    port: int
    cookie_name: str
    cookie_secure: bool
    session_hours: int

    @property
    def session_seconds(self) -> int:
        return self.session_hours * 3600


def load_settings() -> Settings:
    """Build settings from the environment; never raises on a missing value."""
    try:
        port = int(os.environ.get("PORT", "8000"))
    except ValueError:
        port = 8000
    try:
        session_hours = int(os.environ.get("KAFKALENS_SESSION_HOURS", "12"))
    except ValueError:
        session_hours = 12
    secure = os.environ.get("KAFKALENS_COOKIE_SECURE", "false").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }
    return Settings(
        db_path=_resolve_db_path(),
        host=os.environ.get("HOST", "0.0.0.0"),
        port=port,
        cookie_name="kafkalens_session",
        cookie_secure=secure,
        session_hours=max(1, session_hours),
    )
