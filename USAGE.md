# Using Kafkalens Topic Browser

A short walkthrough of the workflows the app is built for. Sign in with
`cenius@cenius.ai` / `cenius` first — every screen below is behind the sign-in wall.

## 1. Get the shape of the cluster — `/dashboard`

The four KPI cells answer "how big is this thing" in one glance: 12 topics, 44
partitions, 2,180 retained messages and the total consumer lag (2,109 messages behind).

Below them:

* **Falling behind** — the five consumer groups with the highest total lag, each row
  linking to that group's lag page. `checkout-service` sits at the top with 1,397.
* **Newest topics** — the most recently created topics with their replication-factor
  badges.
* **Retained messages by topic** — a dense table with a relative bar so the log
  composition is obvious without reading numbers.

## 2. Find a topic — `/topics`

The catalogue lists every topic with partition count, replication-factor badge, retained
messages and when it was created.

* Type `orders` in the filter box: the table narrows as you type (no page reload).
  Type something that matches nothing and the panel says so, names your search term and
  offers to clear it.
* Click **Partitions**, **Replication** or **Messages** to re-sort; the arrow shows the
  direction.

## 3. Inspect one topic — `/topics/orders.events`

The header repeats the topic's replication factor, partition count, retained messages and
cleanup policy. The partition table gives the physical picture: which broker leads each
partition, the current log-end offset, how many messages are retained and how much space
they take. Every row has a **Browse messages** action scoped to that exact partition.

Unknown topic names render a 404 view that names what you asked for and links back.

## 4. Read real messages — `/topics/orders.events/messages`

Newest first, 25 per page. Each summary row shows `offset N`, the partition, the message
key, a truncated value and the time. Click a row and it expands to the full key, the
partition and offset, the exact timestamp and the value pretty-printed as JSON.

* The partition chips at the top scope the view; the selection is part of the URL
  (`?partition=3`) so links are shareable.
* **Load more messages** appends the next older page using a keyset cursor and
  disappears once the retained history is exhausted ("End of retained history").
* A partition with nothing in it says so and suggests switching partitions — try
  `dead-letter.queue`.

## 5. Find out who is behind — `/groups`

Sorted by total lag with the worst first. Each row shows the state badge
(`Stable` / `Empty`), member count, the topics the group has committed against and its
total lag. A group that is fully caught up renders `0 · caught up` rather than a blank.

## 6. Diagnose one group — `/groups/checkout-service`

The headline is the group's total lag, next to the **lag trend**: an inline SVG sparkline
of the last 24 hourly samples with a "vs 1h ago" delta and an up/down arrow. Hover, tap or
tab to a point and the read-out below the chart names that sample's timestamp and lag.

Underneath, the **per-partition lag** table groups every committed partition by topic and
shows committed offset, log-end offset, the lag and a severity bar so the hotspot is
visible without reading numbers. Each row links straight to that partition's messages.

Try the other groups for contrast: `order-fulfilment` is recovering (its trend falls),
`search-indexer` is `Empty` and drifting (its trend rises), `fraud-detector` is fully
caught up.

## 7. Create and delete topics — `/topics/new`, topic detail

**New topic** takes a name (letters, digits, dots, dashes and underscores, up to 80
characters), a partition count (1–50) and a replication factor (1–3). Errors appear next
to the field that caused them — a duplicate name, an out-of-range partition count, an
illegal character — and your values are kept so you can correct one field.

The new topic is persisted immediately: it appears in `/topics` with its partition count
and replication badge, and its detail page lists exactly the partitions you asked for
(they start empty, so the message browser shows the "no messages yet" state).

**Delete topic** on a topic detail page asks for confirmation first, then removes the
topic together with its partitions, messages and every consumer-group offset committed
against it.

## 8. Script it — the JSON API

Every screen is backed by a documented endpoint; the sign-in cookie is all you need:

```bash
curl -c jar -b jar -X POST localhost:8000/api/auth/login \
     -H 'Content-Type: application/json' \
     -d '{"email":"cenius@cenius.ai","password":"cenius"}'

curl -b jar localhost:8000/api/overview
curl -b jar 'localhost:8000/api/topics/orders.events/messages?partition=3&limit=25'
curl -b jar localhost:8000/api/groups/checkout-service/lag
curl -b jar localhost:8000/api/groups/checkout-service/trend
```

Without a session the API answers `401` with
`{"error": "authentication_required", …}` while HTML routes redirect to `/login`.
