"""Message browser: server-rendered first page, keyset paging through the API."""

from __future__ import annotations

from sanic.response import json as json_response
from sanic.response import redirect

from .. import repositories
from ..render import format_clock, format_datetime, humanize_time, pretty_json, truncate_value, render_html

PAGE_SIZE = repositories.MESSAGE_PAGE_DEFAULT


def _parse_partition(raw: str | None, partition_count: int) -> int | None:
    if raw is None or raw == "" or raw == "all":
        return None
    try:
        index = int(raw)
    except (TypeError, ValueError):
        return None
    if 0 <= index < partition_count:
        return index
    return None


def _parse_limit(raw: str | None) -> int:
    """Initial page size for a server-rendered view (JS paging adds more on top)."""
    if not raw:
        return PAGE_SIZE
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return PAGE_SIZE
    return max(PAGE_SIZE, min(value, repositories.MESSAGE_PAGE_MAX * 2))


def _more_href(topic_name: str, partition_index: int | None, limit: int) -> str:
    """No-JS fallback: reload the page with a larger window of history."""
    params = [f"limit={limit + PAGE_SIZE}"]
    if partition_index is not None:
        params.insert(0, f"partition={partition_index}")
    return f"/topics/{topic_name}/messages?" + "&".join(params)


def _message_payload(rows: list[dict]) -> list[dict]:
    return [
        {
            "id": row["id"],
            "partition": row["partition_index"],
            "offset": row["offset"],
            "key": row["key"] or "",
            "value": row["value"],
            "value_pretty": pretty_json(row["value"]),
            "value_preview": truncate_value(row["value"]),
            "timestamp": row["timestamp"],
            "timestamp_human": humanize_time(row["timestamp"]),
            "timestamp_clock": format_clock(row["timestamp"]),
        }
        for row in rows
    ]


def register(app) -> None:
    @app.get("/topics/<topic_name>/messages")
    async def messages_page(request, topic_name: str):
        db = request.app.ctx.db
        topic = await repositories.get_topic(db, topic_name)
        if topic is None:
            return render_html(
                request,
                "404.html",
                status=404,
                title="Topic not found",
                active="topics",
                heading="Topic not found",
                detail=f"No topic named “{topic_name}” exists on this cluster.",
                back_href="/topics",
                back_label="Back to topics",
            )
        partitions = await repositories.list_partitions(db, topic_name)
        selected = _parse_partition(request.args.get("partition"), topic["partition_count"])
        initial_limit = _parse_limit(request.args.get("limit"))
        rows = await repositories.message_page(db, topic_name, selected, None, initial_limit)
        total = await repositories.partition_message_count(db, topic_name, selected)
        has_more = bool(rows) and await repositories.has_message_before(
            db, topic_name, selected, rows[-1]["id"]
        )
        return render_html(
            request,
            "messages.html",
            title=f"Messages · {topic['name']}",
            active="topics",
            topic=topic,
            partitions=partitions,
            selected_partition=selected,
            messages=_message_payload(rows),
            total_in_view=total,
            more_href=_more_href(topic_name, selected, initial_limit),
            has_more=has_more,
            next_before=rows[-1]["id"] if rows else None,
            newest_timestamp=format_datetime(rows[0]["timestamp"]) if rows else None,
        )

    @app.get("/topics/<topic_name>/messages/all")
    async def messages_all(request, topic_name: str):
        return redirect(f"/topics/{topic_name}/messages")

    @app.get("/api/topics/<topic_name>/messages")
    async def api_messages(request, topic_name: str):
        db = request.app.ctx.db
        topic = await repositories.get_topic(db, topic_name)
        if topic is None:
            return json_response(
                {"error": "not_found", "message": f"No topic named {topic_name}."}, status=404
            )
        selected = _parse_partition(request.args.get("partition"), topic["partition_count"])
        before_raw = request.args.get("before")
        before: int | None = None
        if before_raw:
            try:
                before = int(before_raw)
            except ValueError:
                return json_response(
                    {"error": "validation_failed", "message": "before must be a message cursor."},
                    status=400,
                )
        try:
            limit = int(request.args.get("limit", PAGE_SIZE))
        except ValueError:
            limit = PAGE_SIZE
        limit = max(1, min(limit, repositories.MESSAGE_PAGE_MAX))
        rows = await repositories.message_page(db, topic_name, selected, before, limit)
        total = await repositories.partition_message_count(db, topic_name, selected)
        has_more = bool(rows) and await repositories.has_message_before(
            db, topic_name, selected, rows[-1]["id"]
        )
        return json_response(
            {
                "topic": topic["name"],
                "partition": selected,
                "messages": _message_payload(rows),
                "next_before": rows[-1]["id"] if rows else None,
                "has_more": has_more,
                "total": total,
            }
        )
