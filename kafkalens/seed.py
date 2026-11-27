"""Deterministic demo dataset for the modelled Kafka cluster.

One demo user, 12 topics, 44 partitions, 2,180 messages, 6 consumer groups, their
per-partition offsets and 28 hourly lag samples each. Everything is generated from
fixed hashes of the row identity, so two runs produce identical data — no
``random``, no wall-clock drift beyond the seed moment.

The seed is idempotent: it refuses to duplicate rows and is safe to run on every
boot. ``python -m kafkalens.seed --reset`` wipes and rebuilds from scratch.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from . import auth
from .config import _resolve_db_path
from .db import connect_sync, create_schema, iso, utc_now

DEMO_EMAIL = "cenius@cenius.ai"
DEMO_USERNAME = "cenius"
DEMO_PASSWORD = "cenius"
DEMO_DISPLAY_NAME = "Cenius Demo"

LAG_SAMPLE_HOURS = 28

# name, partitions, replication factor, cleanup policy, retained messages, value kind
TOPIC_SPECS: list[tuple[str, int, int, str, int, str]] = [
    ("orders.events", 6, 3, "delete", 520, "order"),
    ("payments.authorized", 6, 3, "delete", 420, "payment"),
    ("checkout.sessions", 4, 2, "delete", 300, "session"),
    ("user.activity", 6, 3, "compact", 375, "activity"),
    ("inventory.updates", 4, 2, "compact", 180, "inventory"),
    ("notifications.email", 3, 2, "delete", 120, "notification"),
    ("notifications.push", 3, 2, "delete", 90, "notification"),
    ("search.queries", 4, 2, "delete", 110, "search"),
    ("fraud.signals", 3, 3, "compact", 40, "fraud"),
    ("analytics.pageviews", 3, 1, "delete", 20, "pageview"),
    ("audit.trail", 1, 3, "compact", 5, "audit"),
    ("dead-letter.queue", 1, 1, "delete", 0, "none"),
]

# How long ago each topic was created (days), newest first for the dashboard panel.
TOPIC_AGE_DAYS = [128, 121, 117, 104, 96, 88, 81, 63, 47, 29, 18, 6]

BROKERS = ["broker-1", "broker-2", "broker-3", "broker-4", "broker-5"]

# name, state, members, topics, per-partition lag, lag history start
GROUP_SPECS: list[dict[str, Any]] = [
    {
        "name": "checkout-service",
        "state": "Stable",
        "members": 4,
        "topics": ["orders.events", "payments.authorized"],
        "lag": [412, 287, 154, 96, 40, 12, 188, 96, 60, 32, 14, 6],
        "history_start_lag": 860,
    },
    {
        "name": "order-fulfilment",
        "state": "Stable",
        "members": 3,
        "topics": ["orders.events", "inventory.updates"],
        "lag": [96, 40, 22, 8, 4, 0, 34, 12, 6, 2],
        "history_start_lag": 900,
    },
    {
        "name": "analytics-pipeline",
        "state": "Stable",
        "members": 2,
        "topics": ["user.activity", "analytics.pageviews", "search.queries"],
        "lag": [30, 18, 9, 4, 2, 0, 6, 3, 1, 12, 7, 3, 1],
        "history_start_lag": 620,
    },
    {
        "name": "notification-dispatcher",
        "state": "Stable",
        "members": 2,
        "topics": ["notifications.email", "notifications.push"],
        "lag": [24, 10, 4, 9, 5, 2],
        "history_start_lag": 280,
    },
    {
        "name": "fraud-detector",
        "state": "Stable",
        "members": 5,
        "topics": ["payments.authorized", "fraud.signals"],
        "lag": [0, 0, 0, 0, 0, 0, 0, 0, 0],
        "history_start_lag": 410,
    },
    {
        "name": "search-indexer",
        "state": "Empty",
        "members": 0,
        "topics": ["search.queries"],
        "lag": [148, 96, 61, 33],
        "history_start_lag": 18,
    },
]

_ORDER_STATUS = ["created", "paid", "picked", "shipped", "delivered", "cancelled"]
_CURRENCIES = ["USD", "EUR", "GBP"]
_CHANNELS = ["web", "ios", "android"]
_PAYMENT_METHODS = ["card", "sepa_transfer", "wallet", "gift_card"]
_PAYMENT_STATUS = ["authorized", "captured", "declined"]
_WAREHOUSES = ["ams-1", "fra-2", "iad-1", "sin-1"]
_ACTIVITY_EVENTS = ["page_view", "product_search", "add_to_cart", "remove_from_cart", "checkout_start"]
_PRODUCT_PATHS = [
    "/products/lumen-desk-lamp",
    "/products/atlas-notebook",
    "/products/kestrel-backpack",
    "/products/tidal-water-bottle",
    "/products/meridian-headphones",
    "/products/orbit-keyboard",
]
_SEARCH_TERMS = [
    "standing desk",
    "usb-c hub",
    "noise cancelling headphones",
    "wireless keyboard",
    "laptop sleeve 14 inch",
    "monitor arm",
]
_FRAUD_RULES = ["velocity", "geo_mismatch", "card_testing", "amount_anomaly"]
_FRAUD_DECISIONS = ["allow", "review", "block"]
_PUSH_TITLES = [
    "Your order has shipped",
    "Payment received, thank you",
    "Your cart is waiting",
    "Delivery arriving today",
    "New arrivals in your size",
]
_AUDIT_ACTIONS = ["topic.create", "topic.delete", "config.update", "acl.grant"]
_CUSTOMERS = [
    "maya.okafor",
    "tomas.lindgren",
    "priya.raman",
    "jonas.weber",
    "amara.diallo",
    "ruth.nakamura",
    "elif.demir",
    "sofia.marchetti",
]


def _digest(seed: str) -> str:
    return hashlib.sha256(seed.encode("utf-8")).hexdigest()


def _rand_int(seed: str, low: int, high: int) -> int:
    """Deterministic integer in ``[low, high]`` derived from a string seed."""
    span = max(1, high - low + 1)
    return low + int(_digest(seed)[:12], 16) % span


def _pick(seed: str, options: list[str]) -> str:
    return options[int(_digest(seed)[:12], 16) % len(options)]


def _suffix(seed: str, length: int = 8) -> str:
    return _digest(seed)[:length]


def _split_evenly(total: int, parts: int) -> list[int]:
    base, remainder = divmod(total, parts)
    return [base + (1 if index < remainder else 0) for index in range(parts)]


def _value_for(kind: str, seed: str) -> tuple[str, dict[str, Any]]:
    """Build a realistic ``(key, value)`` pair for the given topic family."""
    if kind == "order":
        order_id = "ord_" + _suffix(seed, 10)
        return order_id, {
            "order_id": order_id,
            "customer_id": "cus_" + _suffix(seed + ":c", 8),
            "status": _pick(seed + ":st", _ORDER_STATUS),
            "total_cents": _rand_int(seed + ":t", 1490, 48900),
            "currency": _pick(seed + ":cur", _CURRENCIES),
            "item_count": _rand_int(seed + ":i", 1, 6),
            "channel": _pick(seed + ":ch", _CHANNELS),
        }
    if kind == "payment":
        payment_id = "pay_" + _suffix(seed, 10)
        return payment_id, {
            "payment_id": payment_id,
            "order_id": "ord_" + _suffix(seed + ":ord", 10),
            "amount_cents": _rand_int(seed + ":amt", 990, 39900),
            "currency": _pick(seed + ":cur", _CURRENCIES),
            "method": _pick(seed + ":m", _PAYMENT_METHODS),
            "status": _pick(seed + ":st", _PAYMENT_STATUS),
            "risk_score": _rand_int(seed + ":r", 1, 98),
        }
    if kind == "session":
        session_id = "ses_" + _suffix(seed, 12)
        return session_id, {
            "session_id": session_id,
            "customer": _pick(seed + ":u", _CUSTOMERS) + "@example.com",
            "device": _pick(seed + ":d", ["desktop", "mobile", "tablet"]),
            "cart_items": _rand_int(seed + ":c", 0, 7),
            "cart_cents": _rand_int(seed + ":ct", 0, 32000),
            "expires_in_seconds": _rand_int(seed + ":e", 120, 3600),
        }
    if kind == "activity":
        customer = _pick(seed + ":u", _CUSTOMERS)
        return "usr_" + _suffix(seed + ":id", 8), {
            "user_id": "usr_" + _suffix(seed + ":id", 8),
            "customer": customer + "@example.com",
            "event": _pick(seed + ":ev", _ACTIVITY_EVENTS),
            "path": _pick(seed + ":p", _PRODUCT_PATHS),
            "duration_ms": _rand_int(seed + ":d", 320, 42000),
        }
    if kind == "inventory":
        sku = "SKU-" + _suffix(seed, 6).upper()
        return sku, {
            "sku": sku,
            "warehouse": _pick(seed + ":w", _WAREHOUSES),
            "delta": _rand_int(seed + ":d", -40, 120),
            "on_hand": _rand_int(seed + ":oh", 0, 2400),
            "reason": _pick(seed + ":r", ["restock", "sale", "reservation", "write_off"]),
        }
    if kind == "notification":
        customer = _pick(seed + ":u", _CUSTOMERS)
        return customer + "@example.com", {
            "template": _pick(seed + ":t", ["order_shipped", "receipt", "cart_reminder", "arrival"]),
            "to": customer + "@example.com",
            "subject": _pick(seed + ":s", _PUSH_TITLES),
            "attempt": _rand_int(seed + ":a", 1, 3),
            "provider": _pick(seed + ":p", ["sendgrid", "ses", "fcm"]),
        }
    if kind == "search":
        term = _pick(seed + ":q", _SEARCH_TERMS)
        return term, {
            "query": term,
            "results": _rand_int(seed + ":r", 0, 480),
            "duration_ms": _rand_int(seed + ":d", 12, 480),
            "customer": _pick(seed + ":u", _CUSTOMERS) + "@example.com",
            "in_stock_only": _rand_int(seed + ":st", 0, 1) == 1,
        }
    if kind == "fraud":
        signal_id = "sig_" + _suffix(seed, 10)
        return signal_id, {
            "signal_id": signal_id,
            "payment_id": "pay_" + _suffix(seed + ":p", 10),
            "risk_score": _rand_int(seed + ":r", 40, 99),
            "rule": _pick(seed + ":ru", _FRAUD_RULES),
            "decision": _pick(seed + ":d", _FRAUD_DECISIONS),
        }
    if kind == "pageview":
        return _pick(seed + ":p", _PRODUCT_PATHS), {
            "path": _pick(seed + ":p", _PRODUCT_PATHS),
            "referrer": _pick(seed + ":ref", ["google", "newsletter", "direct", "partner-blog"]),
            "device": _pick(seed + ":d", ["desktop", "mobile", "tablet"]),
            "session_id": "ses_" + _suffix(seed + ":s", 12),
        }
    if kind == "audit":
        actor = _pick(seed + ":a", _CUSTOMERS) + "@example.com"
        return actor, {
            "actor": actor,
            "action": _pick(seed + ":ac", _AUDIT_ACTIONS),
            "target": _pick(seed + ":t", ["orders.events", "fraud.signals", "audit.trail"]),
            "source_ip": "10.%d.%d.%d"
            % (
                _rand_int(seed + ":a1", 0, 255),
                _rand_int(seed + ":a2", 0, 255),
                _rand_int(seed + ":a3", 1, 254),
            ),
        }
    raise ValueError(f"unknown value kind: {kind}")


def _lag_history(current: int, start: int, seed_key: str) -> list[int]:
    """Interpolate hourly samples from ``start`` (oldest) to ``current`` (newest)."""
    history: list[int] = []
    for index in range(LAG_SAMPLE_HOURS):
        progress = index / (LAG_SAMPLE_HOURS - 1)
        base = start + (current - start) * (progress ** 1.35)
        wobble = 1 + _rand_int(f"{seed_key}:{index}", -5, 5) / 100.0
        history.append(max(0, int(round(base * wobble))))
    history[-1] = current
    return history


def build_dataset(now: datetime) -> dict[str, Any]:
    """Assemble the whole demo cluster in memory (deterministic for a given ``now``)."""
    topics: list[dict[str, Any]] = []
    messages: list[dict[str, Any]] = []

    for topic_index, (name, partitions, replication, cleanup, total, kind) in enumerate(TOPIC_SPECS):
        created_at = now - timedelta(days=TOPIC_AGE_DAYS[topic_index], hours=topic_index)
        topic = {
            "name": name,
            "partition_count": partitions,
            "replication_factor": replication,
            "cleanup_policy": cleanup,
            "created_at": iso(created_at),
            "partitions": [],
        }
        counts = _split_evenly(total, partitions)
        for partition_index in range(partitions):
            seed = f"{name}:{partition_index}"
            stored = counts[partition_index]
            # Retained messages are the tail of the log; the backlog keeps log-end
            # offsets and consumer lag realistic (Kafka keeps history we did not seed).
            backlog = _rand_int(seed + ":backlog", 420, 4200) if stored else 0
            log_end = stored + backlog
            topic["partitions"].append(
                {
                    "partition_index": partition_index,
                    "leader": BROKERS[(topic_index + partition_index) % len(BROKERS)],
                    "log_end_offset": log_end,
                    "size_bytes": 0,
                }
            )
            # The highest offset is the newest message; walk backwards in time as the
            # offset decreases so message id order matches log order.
            moment = now - timedelta(minutes=7 * topic_index)
            sizes = 0
            for position in range(stored):
                offset = log_end - 1 - position
                seed_message = f"{seed}:{offset}"
                key, value = _value_for(kind, seed_message)
                encoded = json.dumps(value, sort_keys=True, separators=(",", ":"))
                sizes += len(encoded.encode("utf-8")) + len((key or "").encode("utf-8")) + 24
                messages.append(
                    {
                        "topic_name": name,
                        "partition_index": partition_index,
                        "offset": offset,
                        "key": key,
                        "value": encoded,
                        "timestamp": moment,
                    }
                )
                moment = moment - timedelta(seconds=_rand_int(seed_message + ":step", 35, 130))
            topic["partitions"][-1]["size_bytes"] = sizes
        topics.append(topic)

    messages.sort(
        key=lambda item: (item["timestamp"], item["topic_name"], item["partition_index"], item["offset"])
    )

    groups: list[dict[str, Any]] = []
    for group_index, spec in enumerate(GROUP_SPECS):
        offsets: list[dict[str, Any]] = []
        lag_cursor = 0
        for topic_name in spec["topics"]:
            topic = next(item for item in topics if item["name"] == topic_name)
            for partition in topic["partitions"]:
                requested = spec["lag"][lag_cursor] if lag_cursor < len(spec["lag"]) else 0
                lag_cursor += 1
                log_end = partition["log_end_offset"]
                lag = min(requested, log_end)
                offsets.append(
                    {
                        "topic_name": topic_name,
                        "partition_index": partition["partition_index"],
                        "committed_offset": max(0, log_end - lag),
                        "log_end_offset": log_end,
                        "lag": lag,
                    }
                )
        total_lag = sum(row["lag"] for row in offsets)
        history = _lag_history(total_lag, spec["history_start_lag"], f"trend:{spec['name']}")
        groups.append(
            {
                "name": spec["name"],
                "state": spec["state"],
                "member_count": spec["members"],
                "created_at": iso(now - timedelta(days=40 + group_index * 9)),
                "updated_at": iso(now - timedelta(minutes=3 + group_index * 4)),
                "offsets": offsets,
                "total_lag": total_lag,
                "samples": [
                    {
                        "captured_at": iso(now - timedelta(hours=LAG_SAMPLE_HOURS - 1 - index)),
                        "total_lag": value,
                    }
                    for index, value in enumerate(history)
                ],
            }
        )

    return {
        "user": {
            "email": DEMO_EMAIL,
            "username": DEMO_USERNAME,
            "display_name": DEMO_DISPLAY_NAME,
            "password": DEMO_PASSWORD,
        },
        "topics": topics,
        "messages": messages,
        "groups": groups,
    }



_COUNT_SQL = """
SELECT (SELECT COUNT(*) FROM users)           AS user_count,
       (SELECT COUNT(*) FROM topics)          AS topic_count,
       (SELECT COUNT(*) FROM partitions)      AS partition_count,
       (SELECT COUNT(*) FROM messages)        AS message_count,
       (SELECT COUNT(*) FROM consumer_groups) AS group_count,
       (SELECT COUNT(*) FROM lag_samples)     AS lag_sample_count
"""


def _wipe(conn: sqlite3.Connection) -> None:
    """Clear cluster state before a --reset seed; children first, users kept."""
    conn.execute("DELETE FROM lag_samples")
    conn.execute("DELETE FROM group_offsets")
    conn.execute("DELETE FROM sessions")
    conn.execute("DELETE FROM messages")
    conn.execute("DELETE FROM partitions")
    conn.execute("DELETE FROM consumer_groups")
    conn.execute("DELETE FROM topics")


def _counts(conn: sqlite3.Connection) -> dict[str, int]:
    row = conn.execute(_COUNT_SQL).fetchone()
    return {
        "users": int(row["user_count"]),
        "topics": int(row["topic_count"]),
        "partitions": int(row["partition_count"]),
        "messages": int(row["message_count"]),
        "groups": int(row["group_count"]),
        "lag_samples": int(row["lag_sample_count"]),
    }


def seed_database(db_path: Path, reset: bool = False, now: datetime | None = None) -> dict[str, Any]:
    """Seed ``db_path`` if it is empty (or rebuild it when ``reset`` is True).

    Returns ``{"seeded": bool, "counts": {...}}``; re-running on a populated
    database is a no-op rather than an error.
    """
    now = now or utc_now()
    conn = connect_sync(db_path)
    try:
        create_schema(conn)
        existing = _counts(conn)
        if existing["topics"] > 0 and not reset:
            return {"seeded": False, "counts": existing}

        dataset = build_dataset(now)

        with conn:
            if reset:
                _wipe(conn)
            user = dataset["user"]
            password_hash, password_salt = auth.hash_password(user["password"])
            conn.execute(
                """
                INSERT INTO users (email, username, display_name, password_hash, password_salt, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(email) DO UPDATE SET
                    display_name = excluded.display_name,
                    password_hash = excluded.password_hash,
                    password_salt = excluded.password_salt
                """,
                (
                    user["email"],
                    user["username"],
                    user["display_name"],
                    password_hash,
                    password_salt,
                    iso(now),
                ),
            )

        topic_ids: dict[str, int] = {}
        partition_ids: dict[tuple[str, int], int] = {}
        with conn:
            for topic in dataset["topics"]:
                cursor = conn.execute(
                    """
                    INSERT INTO topics (name, partition_count, replication_factor, cleanup_policy, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        topic["name"],
                        topic["partition_count"],
                        topic["replication_factor"],
                        topic["cleanup_policy"],
                        topic["created_at"],
                    ),
                )
                topic_ids[topic["name"]] = int(cursor.lastrowid)
                for partition in topic["partitions"]:
                    partition_cursor = conn.execute(
                        """
                        INSERT INTO partitions (topic_id, partition_index, leader, log_end_offset, size_bytes)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (
                            topic_ids[topic["name"]],
                            partition["partition_index"],
                            partition["leader"],
                            partition["log_end_offset"],
                            partition["size_bytes"],
                        ),
                    )
                    partition_ids[(topic["name"], partition["partition_index"])] = int(
                        partition_cursor.lastrowid
                    )

        with conn:
            conn.executemany(
                """
                INSERT INTO messages (partition_id, topic_id, "offset", key, value, timestamp)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        partition_ids[(message["topic_name"], message["partition_index"])],
                        topic_ids[message["topic_name"]],
                        message["offset"],
                        message["key"],
                        message["value"],
                        iso(message["timestamp"]),
                    )
                    for message in dataset["messages"]
                ],
            )

        with conn:
            for group in dataset["groups"]:
                cursor = conn.execute(
                    """
                    INSERT INTO consumer_groups (name, state, member_count, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        group["name"],
                        group["state"],
                        group["member_count"],
                        group["created_at"],
                        group["updated_at"],
                    ),
                )
                group_id = int(cursor.lastrowid)
                conn.executemany(
                    """
                    INSERT INTO group_offsets (group_id, topic_id, partition_id, committed_offset, log_end_offset, lag)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            group_id,
                            topic_ids[row["topic_name"]],
                            partition_ids[(row["topic_name"], row["partition_index"])],
                            row["committed_offset"],
                            row["log_end_offset"],
                            row["lag"],
                        )
                        for row in group["offsets"]
                    ],
                )
                conn.executemany(
                    "INSERT INTO lag_samples (group_id, captured_at, total_lag) VALUES (?, ?, ?)",
                    [
                        (group_id, sample["captured_at"], sample["total_lag"])
                        for sample in group["samples"]
                    ],
                )

        return {"seeded": True, "counts": _counts(conn)}
    finally:
        conn.close()


def ensure_seeded(db_path: Path) -> dict[str, Any]:
    """Boot-time hook: create the schema and seed only when the data dir is empty."""
    return seed_database(db_path, reset=False)


def _print_counts(result: dict[str, Any], db_path: Path) -> None:
    counts = result["counts"]
    verb = "Seeded" if result["seeded"] else "Already seeded (skipped)"
    print(f"{verb}: {db_path}")
    print(f"  users        {counts['users']}")
    print(f"  topics       {counts['topics']}")
    print(f"  partitions   {counts['partitions']}")
    print(f"  messages     {counts['messages']}")
    print(f"  groups       {counts['groups']}")
    print(f"  lag samples  {counts['lag_samples']}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Seed the Kafkalens demo cluster.")
    parser.add_argument("--reset", action="store_true", help="wipe and rebuild the dataset")
    parser.add_argument("--db", type=Path, default=None, help="SQLite file to seed")
    args = parser.parse_args(argv)
    db_path = args.db or _resolve_db_path()
    result = seed_database(db_path, reset=args.reset)
    _print_counts(result, db_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
