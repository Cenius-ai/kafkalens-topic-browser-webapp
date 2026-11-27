"""Consumer groups: list, detail with per-partition lag, and the lag trend."""

from __future__ import annotations

from collections import OrderedDict

from sanic.response import json as json_response

from .. import repositories
from ..render import render_html, trend_payload


async def _group_context(db, name: str) -> dict | None:
    group = await repositories.get_group(db, name)
    if group is None:
        return None
    rows = await repositories.group_lag_rows(db, name)
    samples = await repositories.group_trend(db, name, 24)
    grouped: "OrderedDict[str, list[dict]]" = OrderedDict()
    for row in rows:
        grouped.setdefault(row["topic_name"], []).append(row)
    max_lag = max((row["lag"] for row in rows), default=0)
    return {
        "group": group,
        "lag_rows": rows,
        "lag_by_topic": grouped,
        "max_lag": max_lag,
        "trend": trend_payload(samples),
        "topic_count": len(grouped),
    }


def register(app) -> None:
    @app.get("/groups")
    async def groups_page(request):
        groups = await repositories.list_groups(request.app.ctx.db)
        return render_html(
            request,
            "groups.html",
            title="Consumer groups",
            active="groups",
            groups=groups,
            total_lag=sum(group["total_lag"] for group in groups),
            max_lag=max((group["total_lag"] for group in groups), default=0),
        )

    @app.get("/groups/<group_name>")
    async def group_detail_page(request, group_name: str):
        context = await _group_context(request.app.ctx.db, group_name)
        if context is None:
            return render_html(
                request,
                "404.html",
                status=404,
                title="Consumer group not found",
                active="groups",
                heading="Consumer group not found",
                detail=f"No consumer group named “{group_name}” is registered on this cluster.",
                back_href="/groups",
                back_label="Back to consumer groups",
            )
        return render_html(
            request,
            "group_detail.html",
            title=context["group"]["name"],
            active="groups",
            **context,
        )

    @app.get("/api/groups")
    async def api_groups(request):
        groups = await repositories.list_groups(request.app.ctx.db)
        return json_response(
            {
                "groups": [
                    {
                        "name": group["name"],
                        "state": group["state"],
                        "members": group["member_count"],
                        "topics": group["topics"],
                        "total_lag": group["total_lag"],
                        "partitions": group["partition_count"],
                    }
                    for group in groups
                ],
                "count": len(groups),
            }
        )

    @app.get("/api/groups/<group_name>")
    async def api_group(request, group_name: str):
        group = await repositories.get_group(request.app.ctx.db, group_name)
        if group is None:
            return json_response(
                {"error": "not_found", "message": f"No consumer group named {group_name}."},
                status=404,
            )
        topics = await repositories.group_topic_names(request.app.ctx.db, group_name)
        return json_response(
            {
                "group": {
                    "name": group["name"],
                    "state": group["state"],
                    "members": group["member_count"],
                    "topics": topics,
                    "total_lag": group["total_lag"],
                    "partitions": group["partition_count"],
                    "updated_at": group["updated_at"],
                }
            }
        )

    @app.get("/api/groups/<group_name>/lag")
    async def api_group_lag(request, group_name: str):
        db = request.app.ctx.db
        if await repositories.get_group(db, group_name) is None:
            return json_response(
                {"error": "not_found", "message": f"No consumer group named {group_name}."},
                status=404,
            )
        rows = await repositories.group_lag_rows(db, group_name)
        total_lag = sum(row["lag"] for row in rows)
        return json_response(
            {
                "group": group_name,
                "total_lag": total_lag,
                "partitions": [
                    {
                        "topic": row["topic_name"],
                        "partition": row["partition_index"],
                        "committed_offset": row["committed_offset"],
                        "log_end_offset": row["log_end_offset"],
                        "lag": row["lag"],
                    }
                    for row in rows
                ],
            }
        )

    @app.get("/api/groups/<group_name>/trend")
    async def api_group_trend(request, group_name: str):
        db = request.app.ctx.db
        if await repositories.get_group(db, group_name) is None:
            return json_response(
                {"error": "not_found", "message": f"No consumer group named {group_name}."},
                status=404,
            )
        samples = await repositories.group_trend(db, group_name, 24)
        payload = trend_payload(samples)
        return json_response(
            {
                "group": group_name,
                "samples": samples,
                "points": len(samples),
                "available": payload["available"],
                "delta_1h": payload.get("delta"),
                "direction": payload.get("direction"),
            }
        )
