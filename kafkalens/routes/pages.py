"""Root and health endpoints."""

from __future__ import annotations

from sanic.response import json as json_response
from sanic.response import redirect


def register(app) -> None:
    @app.get("/")
    async def index(request):
        if getattr(request.ctx, "user", None) is not None:
            return redirect("/dashboard")
        return redirect("/login")

    @app.get("/health")
    async def health(request):
        return json_response({"status": "ok"})
