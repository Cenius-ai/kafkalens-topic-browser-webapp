"""Topic catalogue, topic detail, create and delete."""

from __future__ import annotations

from urllib.parse import quote

from sanic.response import json as json_response
from sanic.response import redirect

from .. import repositories
from ..db import iso, utc_now
from ..render import render_html
from ..seed import BROKERS
from ._helpers import TOPIC_NAME_PATTERN, read_payload

PARTITION_RANGE = (1, 50)
REPLICATION_RANGE = (1, 3)


def _parse_int(raw: str) -> int | None:
    try:
        return int(str(raw).strip())
    except (TypeError, ValueError):
        return None


def validate_topic_form(name_raw: str, partitions_raw: str, replication_raw: str) -> tuple[dict, dict]:
    """Validate the New-topic form server-side, returning ``(values, errors)``."""
    name = (name_raw or "").strip()
    partitions = _parse_int(partitions_raw)
    replication = _parse_int(replication_raw)
    values = {
        "name": name,
        "partitions": "" if partitions is None else str(partitions),
        "replication_factor": "" if replication is None else str(replication),
    }
    errors: dict[str, str] = {}

    if not name:
        errors["name"] = "Topic name is required."
    elif not TOPIC_NAME_PATTERN.match(name):
        errors["name"] = "Use letters, digits, dots, dashes or underscores (max 80 characters)."

    if partitions is None:
        errors["partitions"] = "Enter a whole number of partitions."
    elif not PARTITION_RANGE[0] <= partitions <= PARTITION_RANGE[1]:
        errors["partitions"] = (
            f"Partitions must be between {PARTITION_RANGE[0]} and {PARTITION_RANGE[1]}."
        )

    if replication is None:
        errors["replication_factor"] = "Choose a replication factor."
    elif not REPLICATION_RANGE[0] <= replication <= REPLICATION_RANGE[1]:
        errors["replication_factor"] = (
            f"Replication factor must be between {REPLICATION_RANGE[0]} and "
            f"{REPLICATION_RANGE[1]}."
        )

    return values, errors


async def _topic_detail_context(db, name: str) -> dict | None:
    topic = await repositories.get_topic(db, name)
    if topic is None:
        return None
    partitions = await repositories.list_partitions(db, name)
    return {"topic": topic, "partitions": partitions}


def register(app) -> None:
    @app.get("/topics")
    async def topics_page(request):
        topics = await repositories.list_topics(request.app.ctx.db)
        return render_html(
            request,
            "topics.html",
            title="Topics",
            active="topics",
            topics=topics,
            total_partitions=sum(topic["partition_count"] for topic in topics),
            total_messages=sum(topic["message_count"] for topic in topics),
        )

    @app.get("/topics/new")
    async def topic_new_page(request):
        return render_html(
            request,
            "topic_new.html",
            title="New topic",
            active="topics",
            values={"name": "", "partitions": "3", "replication_factor": "2"},
            errors={},
            form_message="",
            partition_range=PARTITION_RANGE,
            replication_range=REPLICATION_RANGE,
        )

    @app.post("/topics/new")
    async def topic_create_form(request):
        payload = await read_payload(request)
        values, errors = validate_topic_form(
            payload.get("name", ""),
            payload.get("partitions", ""),
            payload.get("replication_factor", ""),
        )
        db = request.app.ctx.db
        if not errors.get("name") and await repositories.topic_exists(db, values["name"]):
            errors["name"] = "A topic with that name already exists."
        if errors:
            return render_html(
                request,
                "topic_new.html",
                status=400,
                title="New topic",
                active="topics",
                values=values,
                errors=errors,
                form_message="Fix the highlighted fields and try again.",
                partition_range=PARTITION_RANGE,
                replication_range=REPLICATION_RANGE,
            )
        await repositories.create_topic(
            db,
            values["name"],
            int(values["partitions"]),
            int(values["replication_factor"]),
            iso(utc_now()),
            BROKERS,
        )
        return redirect(f"/topics/{quote(values['name'])}", status=303)

    @app.get("/topics/<topic_name>")
    async def topic_detail_page(request, topic_name: str):
        if topic_name == "new":
            return redirect("/topics/new")
        context = await _topic_detail_context(request.app.ctx.db, topic_name)
        if context is None:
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
        return render_html(
            request,
            "topic_detail.html",
            title=context["topic"]["name"],
            active="topics",
            **context,
        )

    @app.post("/topics/<topic_name>/delete")
    async def topic_delete_form(request, topic_name: str):
        deleted = await repositories.delete_topic(request.app.ctx.db, topic_name)
        if not deleted:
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
        return redirect("/topics", status=303)

    # ---------------------------------------------------------------- JSON API

    @app.get("/api/topics")
    async def api_topics(request):
        sort = request.args.get("sort", "name")
        direction = request.args.get("direction", "asc")
        topics = await repositories.list_topics(request.app.ctx.db, sort=sort, direction=direction)
        return json_response(
            {
                "topics": [
                    {
                        "name": topic["name"],
                        "partitions": topic["partition_count"],
                        "replication_factor": topic["replication_factor"],
                        "cleanup_policy": topic["cleanup_policy"],
                        "messages": topic["message_count"],
                        "created_at": topic["created_at"],
                    }
                    for topic in topics
                ],
                "count": len(topics),
            }
        )

    @app.post("/api/topics")
    async def api_create_topic(request):
        payload = await read_payload(request)
        values, errors = validate_topic_form(
            payload.get("name", ""),
            payload.get("partitions", ""),
            payload.get("replication_factor", payload.get("replication", "")),
        )
        db = request.app.ctx.db
        if not errors.get("name") and await repositories.topic_exists(db, values["name"]):
            errors["name"] = "A topic with that name already exists."
        if errors:
            return json_response(
                {
                    "error": "validation_failed",
                    "message": "Fix the highlighted fields and try again.",
                    "field_errors": errors,
                },
                status=400,
            )
        await repositories.create_topic(
            db,
            values["name"],
            int(values["partitions"]),
            int(values["replication_factor"]),
            iso(utc_now()),
            BROKERS,
        )
        return json_response(
            {
                "topic": {
                    "name": values["name"],
                    "partitions": int(values["partitions"]),
                    "replication_factor": int(values["replication_factor"]),
                },
                "redirect": f"/topics/{quote(values['name'])}",
            },
            status=201,
        )

    @app.get("/api/topics/<topic_name>")
    async def api_topic(request, topic_name: str):
        topic = await repositories.get_topic(request.app.ctx.db, topic_name)
        if topic is None:
            return json_response(
                {"error": "not_found", "message": f"No topic named {topic_name}."}, status=404
            )
        return json_response(
            {
                "topic": {
                    "name": topic["name"],
                    "partitions": topic["partition_count"],
                    "replication_factor": topic["replication_factor"],
                    "cleanup_policy": topic["cleanup_policy"],
                    "messages": topic["message_count"],
                    "created_at": topic["created_at"],
                }
            }
        )

    @app.get("/api/topics/<topic_name>/partitions")
    async def api_partitions(request, topic_name: str):
        db = request.app.ctx.db
        if await repositories.get_topic(db, topic_name) is None:
            return json_response(
                {"error": "not_found", "message": f"No topic named {topic_name}."}, status=404
            )
        partitions = await repositories.list_partitions(db, topic_name)
        return json_response(
            {
                "partitions": [
                    {
                        "index": row["partition_index"],
                        "leader": row["leader"],
                        "log_end_offset": row["log_end_offset"],
                        "messages": row["message_count"],
                        "size_bytes": row["size_bytes"],
                    }
                    for row in partitions
                ]
            }
        )

    @app.delete("/api/topics/<topic_name>")
    async def api_delete_topic(request, topic_name: str):
        deleted = await repositories.delete_topic(request.app.ctx.db, topic_name)
        if not deleted:
            return json_response(
                {"error": "not_found", "message": f"No topic named {topic_name}."}, status=404
            )
        return json_response({"message": f"Deleted topic {topic_name}.", "name": topic_name})
