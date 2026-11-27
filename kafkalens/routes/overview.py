"""Cluster overview: the dashboard page and its JSON equivalent."""

from __future__ import annotations

from sanic.response import json as json_response

from .. import repositories
from ..render import render_html


async def _overview(db) -> dict:
    counts = await repositories.cluster_counts(db)
    lagging = await repositories.top_lagging_groups(db, limit=5)
    recent = await repositories.recent_topics(db, limit=5)
    topics = await repositories.list_topics(db)
    return {
        "counts": counts,
        "lagging_groups": lagging,
        "recent_topics": recent,
        "topics": topics,
    }


def register(app) -> None:
    @app.get("/dashboard")
    async def dashboard(request):
        data = await _overview(request.app.ctx.db)
        topics = data["topics"]
        max_messages = max((topic["message_count"] for topic in topics), default=0)
        max_lag = max((group["total_lag"] for group in data["lagging_groups"]), default=0)
        return render_html(
            request,
            "dashboard.html",
            title="Cluster overview",
            active="dashboard",
            counts=data["counts"],
            lagging_groups=data["lagging_groups"],
            recent_topics=data["recent_topics"],
            topics=topics,
            max_messages=max_messages,
            max_lag=max_lag,
        )

    @app.get("/api/overview")
    async def api_overview(request):
        data = await _overview(request.app.ctx.db)
        return json_response(
            {
                "counts": data["counts"],
                "lagging_groups": data["lagging_groups"],
                "recent_topics": data["recent_topics"],
                "topics": [
                    {
                        "name": topic["name"],
                        "partitions": topic["partition_count"],
                        "replication_factor": topic["replication_factor"],
                        "messages": topic["message_count"],
                    }
                    for topic in data["topics"]
                ],
            }
        )
