"""Sanic application factory and the sole entrypoint.

``python -m kafkalens`` starts a single process bound to 0.0.0.0:$PORT (8000 by
default). On boot the SQLite schema is created and the demo cluster seeded if the
database is empty, so a bare fresh clone renders real data immediately.
"""

from __future__ import annotations

# Support `python3 kafkalens/app.py` (a launcher may execute this file directly):
# re-run the module as a package member so every relative import resolves.
if __package__ in (None, ""):  # pragma: no cover - direct script execution
    import pathlib as _pathlib
    import runpy as _runpy
    import sys as _sys

    _sys.path.insert(0, str(_pathlib.Path(__file__).resolve().parent.parent))
    _runpy.run_module("kafkalens.app", run_name="__main__", alter_sys=True)
    raise SystemExit(0)

import asyncio
import logging
from pathlib import Path

from sanic import Sanic
from sanic.exceptions import NotFound
from sanic.response import json as json_response

from . import repositories
from .config import load_settings
from .db import iso, open_async, utc_now
from .middleware import install_middleware
from .render import render_html, templates
from .routes import register_routes
from .seed import ensure_seeded

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

log = logging.getLogger("kafkalens")


def create_app() -> Sanic:
    app = Sanic("kafkalens")
    app.ctx.settings = load_settings()
    app.ctx.templates = templates

    app.static("/static", str(STATIC_DIR), name="static")

    @app.before_server_start
    async def prepare(app: Sanic, _loop) -> None:
        settings = app.ctx.settings
        result = await asyncio.to_thread(ensure_seeded, settings.db_path)
        app.ctx.db = await open_async(settings.db_path)
        await repositories.delete_expired_sessions(app.ctx.db, iso(utc_now()))
        counts = result["counts"]
        log.info(
            "%s database at %s (%d topics, %d messages, %d groups)",
            "seeded" if result["seeded"] else "reused",
            settings.db_path,
            counts["topics"],
            counts["messages"],
            counts["groups"],
        )

    @app.after_server_stop
    async def shutdown(app: Sanic, _loop) -> None:
        db = getattr(app.ctx, "db", None)
        if db is not None:
            await db.close()

    @app.exception(NotFound)
    async def handle_not_found(request, _exception):
        if request.path.startswith("/api/"):
            return json_response(
                {"error": "not_found", "message": "Unknown endpoint."}, status=404
            )
        return render_html(
            request,
            "404.html",
            status=404,
            title="Page not found",
            active="",
            heading="Page not found",
            detail="That page does not exist. The cluster is still there, though.",
            back_href="/dashboard",
            back_label="Back to dashboard",
        )

    @app.exception(Exception)
    async def handle_unexpected(request, exception):
        log.error(
            "unhandled error on %s %s: %s", request.method, request.path, exception, exc_info=exception
        )
        if request.path.startswith("/api/"):
            return json_response(
                {"error": "server_error", "message": "Something went wrong on our side."},
                status=500,
            )
        return render_html(
            request,
            "404.html",
            status=500,
            title="Something went wrong",
            active="",
            heading="Something went wrong",
            detail="The request could not be completed. Try again from the dashboard.",
            back_href="/dashboard",
            back_label="Back to dashboard",
        )

    install_middleware(app)
    register_routes(app)
    return app


app = create_app()


def main() -> None:
    settings = app.ctx.settings
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    print(
        f"Kafkalens Topic Browser listening on http://{settings.host}:{settings.port}",
        flush=True,
    )
    app.run(
        host=settings.host,
        port=settings.port,
        single_process=True,
        auto_reload=False,
        access_log=True,
    )


if __name__ == "__main__":
    main()
