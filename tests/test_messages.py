"""Message browser: keyset pagination, partition filtering and empty states."""

from __future__ import annotations


def test_message_page_renders_newest_25(auth_client):
    status, body, _ = auth_client.get("/topics/orders.events/messages")
    assert status == 200
    assert body.count('class="message"') == 25
    assert "offset" in body
    assert "Load more messages" in body


def test_messages_api_returns_newest_first(auth_client):
    status, payload = auth_client.get_json("/api/topics/orders.events/messages?partition=3&limit=25")
    assert status == 200
    offsets = [row["offset"] for row in payload["messages"]]
    assert len(offsets) == 25
    assert offsets == sorted(offsets, reverse=True)
    assert all(row["partition"] == 3 for row in payload["messages"])
    assert payload["has_more"] is True
    first = payload["messages"][0]
    assert first["key"].startswith("ord_")
    assert "order_id" in first["value"]
    assert '"order_id"' in first["value_pretty"]


def test_keyset_pagination_walks_backwards_without_overlap(auth_client):
    status, page_one = auth_client.get_json("/api/topics/orders.events/messages?partition=3&limit=25")
    assert status == 200
    seen = [row["offset"] for row in page_one["messages"]]
    cursor = page_one["next_before"]
    pages = 1

    while page_one["has_more"]:
        status, page_one = auth_client.get_json(
            f"/api/topics/orders.events/messages?partition=3&limit=25&before={cursor}"
        )
        assert status == 200
        offsets = [row["offset"] for row in page_one["messages"]]
        assert offsets, "a page with has_more set must contain messages"
        assert max(offsets) < min(seen), "older pages must not repeat or overlap"
        seen.extend(offsets)
        cursor = page_one["next_before"]
        pages += 1
        assert pages < 20

    assert len(seen) == len(set(seen)) == 87


def test_partition_filter_scopes_the_view(auth_client):
    status, body, _ = auth_client.get("/topics/orders.events/messages?partition=2")
    assert status == 200
    assert 'aria-current="page"' in body
    status, payload = auth_client.get_json("/api/topics/checkout.sessions/messages")
    assert status == 200
    partitions = {row["partition"] for row in payload["messages"]}
    assert len(partitions) > 1


def test_empty_partition_shows_an_empty_state(auth_client):
    status, body, _ = auth_client.get("/topics/dead-letter.queue/messages")
    assert status == 200
    assert "No messages in dead-letter.queue yet" in body

    status, body, _ = auth_client.get("/topics/dead-letter.queue/messages?partition=0")
    assert status == 200
    assert "Partition p0 has no messages" in body
    assert "Show all partitions" in body
    status, payload = auth_client.get_json("/api/topics/dead-letter.queue/messages")
    assert status == 200
    assert payload["messages"] == []
    assert payload["has_more"] is False


def test_invalid_partition_falls_back_to_all(auth_client):
    status, payload = auth_client.get_json("/api/topics/orders.events/messages?partition=99")
    assert status == 200
    assert payload["partition"] is None


def test_bad_cursor_is_a_validation_error(auth_client):
    status, payload = auth_client.get_json("/api/topics/orders.events/messages?before=abc")
    assert status == 400
    assert payload["error"] == "validation_failed"


def test_messages_of_unknown_topic_is_404(auth_client):
    status, body, _ = auth_client.get("/topics/no-such-topic/messages")
    assert status == 404
    assert "Topic not found" in body
