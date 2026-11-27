"""Topics: catalogue, detail, create, validation, delete and the JSON API."""

from __future__ import annotations

import json

SEEDED_TOPICS = [
    "orders.events",
    "payments.authorized",
    "checkout.sessions",
    "user.activity",
    "inventory.updates",
    "notifications.email",
    "notifications.push",
    "search.queries",
    "fraud.signals",
    "analytics.pageviews",
    "audit.trail",
    "dead-letter.queue",
]


def test_topics_page_lists_every_seeded_topic(auth_client):
    status, body, _ = auth_client.get("/topics")
    assert status == 200
    for name in SEEDED_TOPICS:
        assert name in body
    assert "RF 3" in body


def test_topics_api_reports_partition_and_replication_data(auth_client):
    status, payload = auth_client.get_json("/api/topics")
    assert status == 200
    topics = {row["name"]: row for row in payload["topics"]}
    assert len(topics) == 12
    assert sum(row["partitions"] for row in payload["topics"]) == 44
    assert topics["orders.events"]["partitions"] == 6
    assert topics["orders.events"]["replication_factor"] == 3
    assert topics["orders.events"]["messages"] == 520


def test_topic_detail_page_shows_every_partition(auth_client):
    status, body, _ = auth_client.get("/topics/orders.events")
    assert status == 200
    assert "orders.events" in body
    for leader in ("broker-1", "broker-2"):
        assert leader in body
    assert body.count("/messages?partition=") == 6


def test_topic_detail_api_and_partitions_match(auth_client):
    status, payload = auth_client.get_json("/api/topics/orders.events")
    assert status == 200
    assert payload["topic"]["partitions"] == 6
    status, partitions = auth_client.get_json("/api/topics/orders.events/partitions")
    assert status == 200
    assert [row["index"] for row in partitions["partitions"]] == [0, 1, 2, 3, 4, 5]
    for row in partitions["partitions"]:
        assert row["log_end_offset"] >= row["messages"]
        assert row["size_bytes"] > 0


def test_unknown_topic_renders_a_404_view(auth_client):
    status, body, _ = auth_client.get("/topics/does-not-exist")
    assert status == 404
    assert "Topic not found" in body
    assert "/topics" in body


def test_api_unknown_topic_returns_404(auth_client):
    status, payload = auth_client.get_json("/api/topics/does-not-exist")
    assert status == 404
    assert payload["error"] == "not_found"


def test_new_topic_form_renders(auth_client):
    status, body, _ = auth_client.get("/topics/new")
    assert status == 200
    assert 'name="name"' in body
    assert 'name="partitions"' in body
    assert 'name="replication_factor"' in body


def test_create_topic_persists_partitions(fresh_client):
    status, _, headers = fresh_client.post(
        "/topics/new",
        form={"name": "payments.retry", "partitions": "6", "replication_factor": "3"},
    )
    assert status == 303
    assert headers["Location"] == "/topics/payments.retry"

    status, body, _ = fresh_client.get("/topics/payments.retry")
    assert status == 200
    assert "payments.retry" in body
    assert body.count("/messages?partition=") == 6

    status, body, _ = fresh_client.get("/topics")
    assert "payments.retry" in body


def test_create_topic_rejects_duplicate_name(fresh_client):
    status, body, _ = fresh_client.post(
        "/topics/new",
        form={"name": "orders.events", "partitions": "3", "replication_factor": "2"},
    )
    assert status == 400
    assert "A topic with that name already exists." in body
    status, payload = fresh_client.get_json("/api/topics")
    assert len(payload["topics"]) == 12


def test_create_topic_rejects_partition_and_replication_ranges(fresh_client):
    for partitions, expected in (("0", "Partitions must be between 1 and 50."), ("51", "Partitions must be between 1 and 50.")):
        status, body, _ = fresh_client.post(
            "/topics/new",
            form={"name": "range.check", "partitions": partitions, "replication_factor": "2"},
        )
        assert status == 400
        assert expected in body

    status, body, _ = fresh_client.post(
        "/topics/new",
        form={"name": "range.check", "partitions": "3", "replication_factor": "9"},
    )
    assert status == 400
    assert "Replication factor must be between 1 and 3." in body


def test_create_topic_rejects_invalid_characters(fresh_client):
    status, body, _ = fresh_client.post(
        "/topics/new",
        form={"name": "bad name!", "partitions": "3", "replication_factor": "1"},
    )
    assert status == 400
    assert "Use letters, digits, dots, dashes or underscores" in body


def test_api_create_and_delete_topic(fresh_client):
    status, raw, _ = fresh_client.post(
        "/api/topics",
        json_body={"name": "api.created", "partitions": 2, "replication_factor": 1},
    )
    assert status == 201
    assert json.loads(raw)["topic"]["name"] == "api.created"

    status, body, _ = fresh_client.request("DELETE", "/api/topics/api.created")
    assert status == 200
    status, _, _ = fresh_client.get("/topics/api.created")
    assert status == 404


def test_delete_topic_removes_partitions_messages_and_group_offsets(fresh_server, fresh_client):
    connection = fresh_server.connect()
    try:
        before = connection.execute("SELECT COUNT(*) FROM group_offsets").fetchone()[0]
        topic_partitions = connection.execute(
            "SELECT COUNT(*) FROM partitions p JOIN topics t ON t.id = p.topic_id WHERE t.name = 'orders.events'"
        ).fetchone()[0]
        assert topic_partitions == 6
    finally:
        connection.close()

    status, _, headers = fresh_client.post("/topics/orders.events/delete")
    assert status == 303
    assert headers["Location"] == "/topics"

    connection = fresh_server.connect()
    try:
        assert connection.execute(
            "SELECT COUNT(*) FROM topics WHERE name = 'orders.events'"
        ).fetchone()[0] == 0
        assert connection.execute(
            "SELECT COUNT(*) FROM partitions WHERE topic_id NOT IN (SELECT id FROM topics)"
        ).fetchone()[0] == 0
        assert connection.execute(
            "SELECT COUNT(*) FROM messages WHERE topic_id NOT IN (SELECT id FROM topics)"
        ).fetchone()[0] == 0
        assert connection.execute(
            "SELECT COUNT(*) FROM group_offsets WHERE topic_id NOT IN (SELECT id FROM topics)"
        ).fetchone()[0] == 0
        after = connection.execute("SELECT COUNT(*) FROM group_offsets").fetchone()[0]
        assert after < before
    finally:
        connection.close()


def test_topics_api_sorting_uses_an_allowlisted_column(auth_client):
    status, payload = auth_client.get_json("/api/topics?sort=partitions&direction=desc")
    assert status == 200
    counts = [row["partitions"] for row in payload["topics"]]
    assert counts == sorted(counts, reverse=True)

    # An unknown sort key falls back to the name column instead of reaching SQL.
    status, payload = auth_client.get_json("/api/topics?sort=name;DROP%20TABLE%20topics")
    assert status == 200
    assert len(payload["topics"]) == 12


def test_dashboard_summary_tiles(auth_client):
    status, body, _ = auth_client.get("/dashboard")
    assert status == 200
    for value in (">12<", "2,180", "44"):
        assert value in body
    assert "Falling behind" in body
    assert "checkout-service" in body


def test_empty_cluster_states_render_invitations(fresh_server, fresh_client):
    connection = fresh_server.connect()
    try:
        connection.execute("DELETE FROM lag_samples")
        connection.execute("DELETE FROM group_offsets")
        connection.execute("DELETE FROM messages")
        connection.execute("DELETE FROM partitions")
        connection.execute("DELETE FROM topics")
        connection.execute("DELETE FROM consumer_groups")
        connection.commit()
    finally:
        connection.close()

    status, body, _ = fresh_client.get("/dashboard")
    assert status == 200
    assert "No topics on this cluster yet" in body
    assert "/topics/new" in body
    # F2: the empty state links to the Topics page itself, not only the create form.
    assert 'href="/topics"' in body

    status, body, _ = fresh_client.get("/topics")
    assert status == 200
    assert "No topics on this cluster yet" in body

    status, body, _ = fresh_client.get("/groups")
    assert status == 200
    assert "No consumer groups yet" in body

    status, payload = fresh_client.get_json("/api/overview")
    assert status == 200
    assert payload["counts"]["topics"] == 0
    assert payload["counts"]["total_lag"] == 0
