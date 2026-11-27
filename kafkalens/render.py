"""Jinja2 rendering plus the small formatting helpers every template shares."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape
from sanic.response import HTTPResponse, html

from .db import iso, parse_iso, utc_now

TEMPLATES_DIR = Path(__file__).with_name("templates")


def format_int(value: Any) -> str:
    try:
        return f"{int(value):,}"
    except (TypeError, ValueError):
        return "0"


def format_bytes(value: Any) -> str:
    try:
        size = float(value)
    except (TypeError, ValueError):
        return "0 B"
    for unit in ("B", "KiB", "MiB", "GiB"):
        if size < 1024 or unit == "GiB":
            if unit == "B":
                return f"{int(size)} B"
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} GiB"


def _as_datetime(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value
    if not isinstance(value, str) or not value:
        return None
    try:
        return parse_iso(value)
    except ValueError:
        return None


def humanize_time(value: Any) -> str:
    """Render a stored timestamp as 'just now' / '14 minutes ago' / a date."""
    moment = _as_datetime(value)
    if moment is None:
        return "—"
    delta = utc_now() - moment
    seconds = int(delta.total_seconds())
    if seconds < 0:
        return "just now"
    if seconds < 60:
        return "just now"
    minutes = seconds // 60
    if minutes < 60:
        return f"{minutes} minute{'s' if minutes != 1 else ''} ago"
    hours = minutes // 60
    if hours < 24:
        return f"{hours} hour{'s' if hours != 1 else ''} ago"
    days = hours // 24
    if days < 30:
        return f"{days} day{'s' if days != 1 else ''} ago"
    return format_datetime(moment)


def format_datetime(value: Any) -> str:
    moment = _as_datetime(value)
    if moment is None:
        return "—"
    return moment.strftime("%d %b %Y · %H:%M UTC")


def format_clock(value: Any) -> str:
    moment = _as_datetime(value)
    if moment is None:
        return "—"
    return moment.strftime("%H:%M")


def pretty_json(value: str) -> str:
    """Pretty-print a JSON payload; fall back to the raw string when it is not JSON."""
    if not isinstance(value, str):
        return str(value)
    try:
        parsed = json.loads(value)
    except (TypeError, ValueError):
        return value
    return json.dumps(parsed, indent=2, sort_keys=False, ensure_ascii=False)


def truncate_value(value: str, limit: int = 110) -> str:
    if not isinstance(value, str):
        return str(value)
    collapsed = " ".join(value.split())
    if len(collapsed) <= limit:
        return collapsed
    return collapsed[: limit - 1] + "…"


def severity(lag: Any) -> str:
    """Map a lag value to a severity token used for colour + bar width."""
    try:
        value = int(lag)
    except (TypeError, ValueError):
        return "none"
    if value <= 0:
        return "none"
    if value < 50:
        return "low"
    if value < 250:
        return "medium"
    if value < 1000:
        return "high"
    return "critical"


def bar_percent(value: Any, maximum: Any) -> float:
    """Scale a value against the largest value in its region, floored at 3%."""
    try:
        current = float(value)
        peak = float(maximum)
    except (TypeError, ValueError):
        return 0.0
    if peak <= 0 or current <= 0:
        return 0.0
    return round(max(3.0, min(100.0, current / peak * 100.0)), 1)


def relative_span(value: Any) -> str:
    """Human phrase for a duration into the past ('past 24 hours')."""
    moment = _as_datetime(value)
    if moment is None:
        return "—"
    hours = max(1, int((utc_now() - moment).total_seconds() // 3600))
    if hours <= 24:
        return f"past {hours} hour{'s' if hours != 1 else ''}"
    days = hours // 24
    return f"past {days} day{'s' if days != 1 else ''}"


class TemplateEngine:
    """Thin wrapper over a single auto-escaping Jinja2 environment."""

    def __init__(self) -> None:
        self.env = Environment(
            loader=FileSystemLoader(str(TEMPLATES_DIR)),
            autoescape=select_autoescape(["html", "xml"]),
            trim_blocks=True,
            lstrip_blocks=True,
        )
        self.env.filters.update(
            {
                "format_int": format_int,
                "format_bytes": format_bytes,
                "humanize": humanize_time,
                "format_datetime": format_datetime,
                "format_clock": format_clock,
                "pretty_json": pretty_json,
                "truncate_value": truncate_value,
                "severity": severity,
                "bar_percent": bar_percent,
                "relative_span": relative_span,
            }
        )
        self.env.globals["app_name"] = "Kafkalens Topic Browser"

    def render(self, template_name: str, **context: Any) -> str:
        return self.env.get_template(template_name).render(**context)


templates = TemplateEngine()


def render_html(request, template_name: str, *, status: int = 200, **context: Any) -> HTTPResponse:
    """Render a template with the context every page needs and return an HTML response."""
    payload: dict[str, Any] = {
        "current_user": getattr(request.ctx, "user", None),
        "active": "",
        "now_iso": iso(utc_now()),
    }
    payload.update(context)
    body = request.app.ctx.templates.render(template_name, **payload)
    return html(body, status=status)


def trend_payload(samples: list[dict]) -> dict[str, Any]:
    """Turn lag samples into SVG geometry for the inline sparkline."""
    values = [int(sample["total_lag"]) for sample in samples]
    if len(values) < 2:
        return {"available": False, "samples": samples}
    width, height, pad_top, pad_bottom, pad_x = 640.0, 150.0, 14.0, 20.0, 10.0
    low = min(values)
    high = max(values)
    span = max(1, high - low)
    step = (width - pad_x * 2) / (len(values) - 1)
    usable = height - pad_top - pad_bottom
    points = []
    for index, (sample, value) in enumerate(zip(samples, values)):
        x = round(pad_x + index * step, 2)
        y = round(pad_top + (1 - (value - low) / span) * usable, 2)
        points.append(
            {
                "x": x,
                "y": y,
                "lag": value,
                "label": format_datetime(sample["captured_at"]),
                "clock": format_clock(sample["captured_at"]),
            }
        )
    polyline = " ".join(f"{point['x']},{point['y']}" for point in points)
    baseline = height - pad_bottom
    area = (
        f"M{pad_x},{baseline} L{polyline.replace(' ', ' L')} "
        f"L{round(width - pad_x, 2)},{baseline} Z"
    )
    latest = values[-1]
    previous = values[-2]
    delta = latest - previous
    return {
        "available": True,
        "samples": samples,
        "points": points,
        "polyline": polyline,
        "area": area,
        "width": width,
        "height": height,
        "latest": latest,
        "previous": previous,
        "delta": delta,
        "delta_hours": 1,
        "direction": "up" if delta > 0 else ("down" if delta < 0 else "flat"),
        "high": high,
        "low": low,
        "first_clock": points[0]["clock"],
        "last_clock": points[-1]["clock"],
        "first_label": _as_datetime(samples[0]["captured_at"]).strftime("%d %b %H:%M"),
        "last_label": _as_datetime(samples[-1]["captured_at"]).strftime("%d %b %H:%M"),
        "window": relative_span(samples[0]["captured_at"]),
    }


def next_hour(moment: datetime | None = None) -> datetime:
    base = moment or utc_now()
    return base + timedelta(hours=1)


__all__ = [
    "TEMPLATES_DIR",
    "TemplateEngine",
    "render_html",
    "templates",
    "trend_payload",
    "utc_now",
    "timezone",
]
