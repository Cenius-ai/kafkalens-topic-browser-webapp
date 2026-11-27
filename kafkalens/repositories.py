"""The single data-access layer.

Every SQL statement in the application lives here as a fixed, literal string; every
caller-supplied value is bound as a parameter. There is no string interpolation into
SQL anywhere — no f-strings, no concatenation, no identifier building. Ordering that
depends on a client choice is applied in Python over a fixed allowlist of sort keys,
so nothing from a request ever reaches query text.
"""

from __future__ import annotations

from typing import Any, Callable, Iterable

import aiosqlite

# Allowlist of client selectable sort keys; each maps to a Python accessor, never SQL.
TOPIC_SORT_KEYS: dict[str, Callable[[dict], Any]] = {
    "name": lambda topic: topic["name"].lower(),
    "partitions": lambda topic: topic["partition_count"],
    "replication": lambda topic: topic["replication_factor"],
    "messages": lambda topic: topic["message_count"],
}

MESSAGE_PAGE_DEFAULT = 25
MESSAGE_PAGE_MAX = 100


def _row_to_dict(row: aiosqlite.Row | None) -> dict[str, Any] | None:
    return dict(row) if row is not None else None


def _rows_to_dicts(rows: Iterable[aiosqlite.Row]) -> list[dict[str, Any]]:
    return [dict(row) for row in rows]


# --------------------------------------------------------------------------- users

_USER_BY_IDENTIFIER = """
SELECT id, email, username, display_name, password_hash, password_salt, created_at
  FROM users
 WHERE lower(email) = lower(:identifier) OR lower(username) = lower(:identifier)
 LIMIT 1
"""

_USER_BY_ID = "SELECT id, email, username, display_name FROM users WHERE id = :user_id"


async def get_user_by_identifier(db: aiosqlite.Connection, identifier: str) -> dict | None:
    """Look a user up by email or username (both case-insensitive)."""
    cursor = await db.execute(_USER_BY_IDENTIFIER, {"identifier": identifier})
    return _row_to_dict(await cursor.fetchone())


async def get_user_by_id(db: aiosqlite.Connection, user_id: int) -> dict | None:
    cursor = await db.execute(_USER_BY_ID, {"user_id": user_id})
    return _row_to_dict(await cursor.fetchone())


# ------------------------------------------------------------------------ sessions

_SESSION_INSERT = (
    "INSERT INTO sessions (token, user_id, created_at, expires_at)"
    " VALUES (:token, :user_id, :created_at, :expires_at)"
)

_SESSION_SELECT = """
SELECT u.id, u.email, u.username, u.display_name
  FROM sessions s
  JOIN users u ON u.id = s.user_id
 WHERE s.token = :token AND s.expires_at > :now
"""

_SESSION_DELETE = "DELETE FROM sessions WHERE token = :token"
_SESSION_DELETE_EXPIRED = "DELETE FROM sessions WHERE expires_at <= :now"


async def create_session(
    db: aiosqlite.Connection, token: str, user_id: int, created_at: str, expires_at: str
) -> None:
    await db.execute(
        _SESSION_INSERT,
        {
            "token": token,
            "user_id": user_id,
            "created_at": created_at,
            "expires_at": expires_at,
        },
    )
    await db.commit()


async def fetch_session_user(
    db: aiosqlite.Connection, token: str, now_iso: str
) -> dict | None:
    cursor = await db.execute(_SESSION_SELECT, {"token": token, "now": now_iso})
    return _row_to_dict(await cursor.fetchone())


async def delete_session(db: aiosqlite.Connection, token: str) -> None:
    await db.execute(_SESSION_DELETE, {"token": token})
    await db.commit()


async def delete_expired_sessions(db: aiosqlite.Connection, now_iso: str) -> None:
    await db.execute(_SESSION_DELETE_EXPIRED, {"now": now_iso})
    await db.commit()


# ------------------------------------------------------------------------ overview

_CLUSTER_COUNTS = """
SELECT (SELECT COUNT(*) FROM topics)                       AS topic_count,
       (SELECT COUNT(*) FROM partitions)                   AS partition_count,
       (SELECT COUNT(*) FROM messages)                     AS message_count,
       (SELECT COUNT(*) FROM consumer_groups)              AS group_count,
       (SELECT COALESCE(SUM(lag), 0) FROM group_offsets)   AS total_lag
"""

_TOP_LAGGING_GROUPS = """
SELECT g.name,
       g.state,
       g.member_count,
       COALESCE(SUM(go.lag), 0) AS total_lag,
       COUNT(go.id)             AS partition_count
  FROM consumer_groups g
  LEFT JOIN group_offsets go ON go.group_id = g.id
 GROUP BY g.id
HAVING total_lag > 0
 ORDER BY total_lag DESC, g.name ASC
 LIMIT :limit
"""

_RECENT_TOPICS = """
SELECT t.name,
       t.replication_factor,
       t.partition_count,
       t.created_at,
       (SELECT COUNT(*) FROM messages m WHERE m.topic_id = t.id) AS message_count
  FROM topics t
 ORDER BY t.created_at DESC, t.name ASC
 LIMIT :limit
"""


async def cluster_counts(db: aiosqlite.Connection) -> dict[str, int]:
    cursor = await db.execute(_CLUSTER_COUNTS)
    row = await cursor.fetchone()
    return {
        "topics": int(row["topic_count"] or 0),
        "partitions": int(row["partition_count"] or 0),
        "messages": int(row["message_count"] or 0),
        "groups": int(row["group_count"] or 0),
        "total_lag": int(row["total_lag"] or 0),
    }


async def top_lagging_groups(db: aiosqlite.Connection, limit: int = 5) -> list[dict]:
    cursor = await db.execute(_TOP_LAGGING_GROUPS, {"limit": limit})
    return _rows_to_dicts(await cursor.fetchall())


async def recent_topics(db: aiosqlite.Connection, limit: int = 5) -> list[dict]:
    cursor = await db.execute(_RECENT_TOPICS, {"limit": limit})
    return _rows_to_dicts(await cursor.fetchall())


# -------------------------------------------------------------------------- topics

_TOPIC_LIST = """
SELECT t.id,
       t.name,
       t.partition_count,
       t.replication_factor,
       t.cleanup_policy,
       t.created_at,
       (SELECT COUNT(*) FROM messages m WHERE m.topic_id = t.id) AS message_count
  FROM topics t
"""

_TOPIC_BY_NAME = """
SELECT t.id,
       t.name,
       t.partition_count,
       t.replication_factor,
       t.cleanup_policy,
       t.created_at,
       (SELECT COUNT(*) FROM messages m WHERE m.topic_id = t.id) AS message_count
  FROM topics t
 WHERE t.name = :name
"""

_TOPIC_EXISTS = "SELECT 1 FROM topics WHERE name = :name LIMIT 1"

_TOPIC_INSERT = """
INSERT INTO topics (name, partition_count, replication_factor, cleanup_policy, created_at)
VALUES (:name, :partition_count, :replication_factor, :cleanup_policy, :created_at)
"""

_PARTITION_INSERT = """
INSERT INTO partitions (topic_id, partition_index, leader, log_end_offset, size_bytes)
VALUES (:topic_id, :partition_index, :leader, 0, 0)
"""

_MESSAGES_BY_TOPIC_DELETE = "DELETE FROM messages WHERE topic_id = :topic_id"
_GROUP_OFFSETS_BY_TOPIC_DELETE = "DELETE FROM group_offsets WHERE topic_id = :topic_id"
_PARTITIONS_BY_TOPIC_DELETE = "DELETE FROM partitions WHERE topic_id = :topic_id"
_TOPIC_DELETE = "DELETE FROM topics WHERE id = :topic_id"


async def list_topics(
    db: aiosqlite.Connection, sort: str = "name", direction: str = "asc"
) -> list[dict]:
    """All topics, ordered in Python by an allowlisted key (12 rows: no SQL sorting)."""
    cursor = await db.execute(_TOPIC_LIST)
    topics = _rows_to_dicts(await cursor.fetchall())
    accessor = TOPIC_SORT_KEYS.get(str(sort), TOPIC_SORT_KEYS["name"])
    topics.sort(key=lambda topic: (accessor(topic), topic["name"].lower()))
    if str(direction).lower() == "desc":
        topics.reverse()
    return topics


async def get_topic(db: aiosqlite.Connection, name: str) -> dict | None:
    cursor = await db.execute(_TOPIC_BY_NAME, {"name": name})
    return _row_to_dict(await cursor.fetchone())


async def topic_exists(db: aiosqlite.Connection, name: str) -> bool:
    cursor = await db.execute(_TOPIC_EXISTS, {"name": name})
    return await cursor.fetchone() is not None


async def create_topic(
    db: aiosqlite.Connection,
    name: str,
    partition_count: int,
    replication_factor: int,
    created_at: str,
    leaders: list[str] | tuple[str, ...],
    cleanup_policy: str = "delete",
) -> int:
    """Insert a topic and its partition rows in one transaction."""
    cursor = await db.execute(
        _TOPIC_INSERT,
        {
            "name": name,
            "partition_count": partition_count,
            "replication_factor": replication_factor,
            "cleanup_policy": cleanup_policy,
            "created_at": created_at,
        },
    )
    topic_id = int(cursor.lastrowid or 0)
    rows = [
        {
            "topic_id": topic_id,
            "partition_index": index,
            "leader": leaders[index % len(leaders)],
        }
        for index in range(partition_count)
    ]
    await db.executemany(_PARTITION_INSERT, rows)
    await db.commit()
    return topic_id


async def delete_topic(db: aiosqlite.Connection, name: str) -> bool:
    """Delete a topic and everything hanging off it."""
    topic = await get_topic(db, name)
    if topic is None:
        return False
    topic_id = topic["id"]
    await db.execute(_MESSAGES_BY_TOPIC_DELETE, {"topic_id": topic_id})
    await db.execute(_GROUP_OFFSETS_BY_TOPIC_DELETE, {"topic_id": topic_id})
    await db.execute(_PARTITIONS_BY_TOPIC_DELETE, {"topic_id": topic_id})
    await db.execute(_TOPIC_DELETE, {"topic_id": topic_id})
    await db.commit()
    return True


# ---------------------------------------------------------------------- partitions

_PARTITIONS_BY_TOPIC = """
SELECT p.id,
       p.partition_index,
       p.leader,
       p.log_end_offset,
       p.size_bytes,
       (SELECT COUNT(*) FROM messages m WHERE m.partition_id = p.id) AS message_count
  FROM partitions p
  JOIN topics t ON t.id = p.topic_id
 WHERE t.name = :name
 ORDER BY p.partition_index ASC
"""


async def list_partitions(db: aiosqlite.Connection, topic_name: str) -> list[dict]:
    cursor = await db.execute(_PARTITIONS_BY_TOPIC, {"name": topic_name})
    return _rows_to_dicts(await cursor.fetchall())


# ------------------------------------------------------------------------ messages

# The partition filter and the keyset cursor are optional; both are expressed as
# bound parameters with a NULL guard, so one literal query covers every case.
_MESSAGE_PAGE = """
SELECT m.id,
       m."offset" AS offset,
       m.key,
       m.value,
       m.timestamp,
       p.partition_index
  FROM messages m
  JOIN topics t ON t.id = m.topic_id
  JOIN partitions p ON p.id = m.partition_id
 WHERE t.name = :topic
   AND (:partition IS NULL OR p.partition_index = :partition)
   AND (:before IS NULL OR m.id < :before)
 ORDER BY m.id DESC
 LIMIT :limit
"""

_MESSAGE_BEFORE_EXISTS = """
SELECT 1
  FROM messages m
  JOIN topics t ON t.id = m.topic_id
  JOIN partitions p ON p.id = m.partition_id
 WHERE t.name = :topic
   AND (:partition IS NULL OR p.partition_index = :partition)
   AND m.id < :before
 LIMIT 1
"""

_MESSAGE_COUNT = """
SELECT COUNT(*) AS message_count
  FROM messages m
  JOIN topics t ON t.id = m.topic_id
  JOIN partitions p ON p.id = m.partition_id
 WHERE t.name = :topic
   AND (:partition IS NULL OR p.partition_index = :partition)
"""


async def message_page(
    db: aiosqlite.Connection,
    topic_name: str,
    partition_index: int | None,
    before_id: int | None,
    limit: int = MESSAGE_PAGE_DEFAULT,
) -> list[dict]:
    """Newest-first keyset page over a topic (optionally one partition).

    ``messages.id`` grows with the write timestamp across the whole cluster, so it is
    a stable cursor; within a single partition it moves in step with ``offset``.
    """
    clamped = max(1, min(int(limit), MESSAGE_PAGE_MAX))
    cursor = await db.execute(
        _MESSAGE_PAGE,
        {
            "topic": topic_name,
            "partition": partition_index,
            "before": before_id,
            "limit": clamped,
        },
    )
    return _rows_to_dicts(await cursor.fetchall())


async def has_message_before(
    db: aiosqlite.Connection,
    topic_name: str,
    partition_index: int | None,
    before_id: int,
) -> bool:
    """True when at least one older message exists past the keyset cursor."""
    cursor = await db.execute(
        _MESSAGE_BEFORE_EXISTS,
        {"topic": topic_name, "partition": partition_index, "before": before_id},
    )
    return await cursor.fetchone() is not None


async def partition_message_count(
    db: aiosqlite.Connection, topic_name: str, partition_index: int | None
) -> int:
    cursor = await db.execute(
        _MESSAGE_COUNT, {"topic": topic_name, "partition": partition_index}
    )
    row = await cursor.fetchone()
    return int(row["message_count"] or 0)


# -------------------------------------------------------------------------- groups

_GROUP_LIST = """
SELECT g.id,
       g.name,
       g.state,
       g.member_count,
       g.updated_at,
       COALESCE(SUM(go.lag), 0) AS total_lag,
       COUNT(go.id)             AS partition_count
  FROM consumer_groups g
  LEFT JOIN group_offsets go ON go.group_id = g.id
 GROUP BY g.id
 ORDER BY total_lag DESC, g.name ASC
"""

_GROUP_TOPICS = """
SELECT DISTINCT go.group_id, t.name
  FROM group_offsets go
  JOIN topics t ON t.id = go.topic_id
 ORDER BY t.name ASC
"""

_GROUP_BY_NAME = """
SELECT g.id,
       g.name,
       g.state,
       g.member_count,
       g.created_at,
       g.updated_at,
       COALESCE(SUM(go.lag), 0) AS total_lag,
       COUNT(go.id)             AS partition_count
  FROM consumer_groups g
  LEFT JOIN group_offsets go ON go.group_id = g.id
 WHERE g.name = :name
 GROUP BY g.id
"""

_GROUP_LAG_ROWS = """
SELECT t.name            AS topic_name,
       p.partition_index AS partition_index,
       go.committed_offset AS committed_offset,
       go.log_end_offset AS log_end_offset,
       go.lag            AS lag
  FROM group_offsets go
  JOIN consumer_groups g ON g.id = go.group_id
  JOIN partitions p ON p.id = go.partition_id
  JOIN topics t ON t.id = p.topic_id
 WHERE g.name = :name
 ORDER BY go.lag DESC, t.name ASC, p.partition_index ASC
"""

_GROUP_TREND = """
SELECT ls.captured_at, ls.total_lag
  FROM lag_samples ls
  JOIN consumer_groups g ON g.id = ls.group_id
 WHERE g.name = :name
 ORDER BY ls.captured_at DESC
 LIMIT :limit
"""

_GROUP_TOPIC_NAMES = """
SELECT DISTINCT t.name
  FROM group_offsets go
  JOIN consumer_groups g ON g.id = go.group_id
  JOIN topics t ON t.id = go.topic_id
 WHERE g.name = :name
 ORDER BY t.name ASC
"""


async def list_groups(db: aiosqlite.Connection) -> list[dict]:
    cursor = await db.execute(_GROUP_LIST)
    groups = _rows_to_dicts(await cursor.fetchall())
    if not groups:
        return groups
    topics_cursor = await db.execute(_GROUP_TOPICS)
    topics: dict[int, list[str]] = {}
    for row in await topics_cursor.fetchall():
        topics.setdefault(int(row["group_id"]), []).append(row["name"])
    for group in groups:
        group["topics"] = topics.get(int(group["id"]), [])
    return groups


async def get_group(db: aiosqlite.Connection, name: str) -> dict | None:
    cursor = await db.execute(_GROUP_BY_NAME, {"name": name})
    return _row_to_dict(await cursor.fetchone())


async def group_lag_rows(db: aiosqlite.Connection, group_name: str) -> list[dict]:
    cursor = await db.execute(_GROUP_LAG_ROWS, {"name": group_name})
    return _rows_to_dicts(await cursor.fetchall())


async def group_trend(
    db: aiosqlite.Connection, group_name: str, limit: int = 24
) -> list[dict]:
    """The most recent ``limit`` lag samples, oldest first (chart order)."""
    cursor = await db.execute(_GROUP_TREND, {"name": group_name, "limit": limit})
    rows = _rows_to_dicts(await cursor.fetchall())
    rows.reverse()
    return rows


async def group_topic_names(db: aiosqlite.Connection, group_name: str) -> list[str]:
    cursor = await db.execute(_GROUP_TOPIC_NAMES, {"name": group_name})
    return [row["name"] for row in await cursor.fetchall()]
