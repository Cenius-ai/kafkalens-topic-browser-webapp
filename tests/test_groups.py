"""Consumer groups: list ordering, per-partition lag and the lag trend."""

from __future__ import annotations


def test_group_list_is_sorted_by_lag_descending(auth_client):
    status, body, _ = auth_client.get("/groups")
    assert status == 200
    assert "checkout-service" in body
    assert 'aria-sort="descending"' in body

    status, payload = auth_client.get_json("/api/groups")
    assert status == 200
    lags = [group["total_lag"] for group in payload["groups"]]
    assert lags == sorted(lags, reverse=True)
    assert payload["groups"][0]["name"] == "checkout-service"
    assert payload["groups"][0]["total_lag"] == 1397
    assert set(payload["groups"][0]["topics"]) == {"orders.events", "payments.authorized"}


def test_caught_up_group_renders_a_neutral_zero(auth_client):
    status, body, _ = auth_client.get("/groups")
    assert status == 200
    assert "fraud-detector" in body
    assert "0 · caught up" in body
    assert "Stable" in body
    assert "Empty" in body


def test_group_detail_shows_per_partition_lag(auth_client):
    status, body, _ = auth_client.get("/groups/checkout-service")
    assert status == 200
    assert "Total lag" in body
    assert "1,397" in body
    assert "orders.events" in body
    assert "payments.authorized" in body
    assert body.count("/messages?partition=") == 12


def test_group_lag_api_matches_log_end_maths(auth_client):
    status, payload = auth_client.get_json("/api/groups/checkout-service/lag")
    assert status == 200
    assert payload["total_lag"] == 1397
    rows = payload["partitions"]
    assert len(rows) == 12
    for row in rows:
        assert row["committed_offset"] + row["lag"] == row["log_end_offset"]
    assert rows[0]["lag"] >= rows[-1]["lag"]


def test_lag_trend_api_returns_24_samples_with_delta(auth_client):
    status, payload = auth_client.get_json("/api/groups/checkout-service/trend")
    assert status == 200
    assert payload["available"] is True
    assert payload["points"] == 24
    assert len(payload["samples"]) == 24
    assert payload["direction"] in {"up", "down", "flat"}
    stamps = [sample["captured_at"] for sample in payload["samples"]]
    assert stamps == sorted(stamps)


def test_group_detail_renders_the_sparkline(auth_client):
    status, body, _ = auth_client.get("/groups/checkout-service")
    assert status == 200
    assert body.count('class="sparkline__point"') == 24
    assert "vs 1h ago" in body
    assert "<polyline" in body


def test_sparse_history_falls_back_to_a_message(fresh_server, fresh_client):
    connection = fresh_server.connect()
    try:
        group_id = connection.execute(
            "SELECT id FROM consumer_groups WHERE name = 'analytics-pipeline'"
        ).fetchone()[0]
        connection.execute(
            "DELETE FROM lag_samples WHERE group_id = ? AND captured_at < (SELECT MAX(captured_at) FROM lag_samples WHERE group_id = ?)",
            (group_id, group_id),
        )
        connection.commit()
    finally:
        connection.close()

    status, body, _ = fresh_client.get("/groups/analytics-pipeline")
    assert status == 200
    assert "Not enough history yet" in body
    assert 'class="sparkline__point"' not in body
    # The rest of the page is unaffected.
    assert "Per-partition lag" in body

    status, payload = fresh_client.get_json("/api/groups/analytics-pipeline/trend")
    assert status == 200
    assert payload["available"] is False


def test_group_without_committed_offsets_shows_an_empty_state(fresh_server, fresh_client):
    connection = fresh_server.connect()
    try:
        topic_id = connection.execute(
            "SELECT id FROM topics WHERE name = 'audit.trail'"
        ).fetchone()[0]
        connection.execute(
            "INSERT INTO consumer_groups (name, state, member_count, created_at, updated_at)"
            " VALUES ('stalled-consumer', 'Empty', 0, '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')"
        )
        group_id = connection.execute(
            "SELECT id FROM consumer_groups WHERE name = 'stalled-consumer'"
        ).fetchone()[0]
        connection.execute(
            "INSERT INTO lag_samples (group_id, captured_at, total_lag) VALUES (?, '2026-01-01T00:00:00Z', 0)",
            (group_id,),
        )
        connection.commit()
    finally:
        connection.close()

    status, body, _ = fresh_client.get("/groups/stalled-consumer")
    assert status == 200
    assert "has not committed offsets yet" in body
    assert "Not enough history yet" in body
    status, payload = fresh_client.get_json("/api/groups/stalled-consumer/lag")
    assert status == 200
    assert payload["partitions"] == []


def test_unknown_group_renders_a_404_view(auth_client):
    status, body, _ = auth_client.get("/groups/no-such-group")
    assert status == 404
    assert "Consumer group not found" in body
    assert "/groups" in body


def test_group_api_404_for_unknown_group(auth_client):
    status, payload = auth_client.get_json("/api/groups/no-such-group/lag")
    assert status == 404
    assert payload["error"] == "not_found"
