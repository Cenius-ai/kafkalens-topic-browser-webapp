"""Route registration. Each module owns one resource area."""

from __future__ import annotations

from sanic import Sanic

from . import auth, groups, messages, overview, pages, topics


def register_routes(app: Sanic) -> None:
    auth.register(app)
    pages.register(app)
    overview.register(app)
    topics.register(app)
    messages.register(app)
    groups.register(app)
