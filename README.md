# Kafkalens Topic Browser — complete Full-stack app monitoring dashboard example app

**Kafkalens Topic Browser** is a free, open-source monitoring dashboard written in Full-stack app. Kafkalens Topic Browser is a full-stack, open-source web app for exploring a Kafka cluster's shape: seeded topics with their partition counts and replication factors, consumer groups with per-partition lag, a message…. Every Kafkalens Topic Browser file — code, design, seeded demo data — ships in this repository under the Apache-2.0 license. Self-host it, or [remix Kafkalens Topic Browser on cenius.ai](https://cenius.ai/marketplace/p/kafkalens-topic-browser?ref=gh&utm_campaign=kafkalens-topic-browser-webapp) to get a custom build with full rebrand rights.


[![License: Apache 2.0](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE) ![Stack](https://img.shields.io/badge/Stack-Full--stack%20app-3b82f6) [![Built with cenius.ai](https://img.shields.io/badge/Built%20with-cenius.ai-8b5cf6)](https://cenius.ai)

[![Open in cenius.ai](https://img.shields.io/badge/▶%20Open%20%26%20edit%20in-cenius.ai-8b5cf6?style=for-the-badge)](https://cenius.ai/marketplace/p/kafkalens-topic-browser?ref=gh&utm_campaign=kafkalens-topic-browser-webapp)

> **▶ [Open & edit in cenius.ai](https://cenius.ai/marketplace/p/kafkalens-topic-browser?ref=gh&utm_campaign=kafkalens-topic-browser-webapp)** — one click to an editable workspace: describe changes in plain English, get an instant preview, one-click deploy and host. Modifications made on the platform come with full rebrand & relicense rights.

_Local clone? See [Quick start](#quick-start) below. cenius.ai is the zero-setup path._

## Demo

![Kafkalens Topic Browser — monitoring dashboard](.github/media/poster.png)

![Kafkalens Topic Browser demo — monitoring dashboard built with Full-stack app](.github/media/hero_flagship.gif)

▶ **[Full demo walkthrough](https://cenius.ai/marketplace/p/kafkalens-topic-browser?ref=gh&utm_campaign=kafkalens-topic-browser-webapp)** — watch it on the project page · [download MP4](.github/media/demo.mp4)

## Screenshots

<img src=".github/media/shot-1.png" width="32%" alt="Kafkalens Topic Browser monitoring dashboard screenshot 1"/> <img src=".github/media/shot-2.png" width="32%" alt="Kafkalens Topic Browser monitoring dashboard screenshot 2"/> <img src=".github/media/shot-3.png" width="32%" alt="Kafkalens Topic Browser monitoring dashboard screenshot 3"/>

## Features

- Sign in with email and password
- Cluster overview dashboard
- Topic list with partitions and replication factor
- Topic detail with per-partition breakdown
- Message browser (key, value, offset)
- Consumer group list
- Per-partition lag for a consumer group
- Lag trend per consumer group
- Create and delete topics

## Quick start

```bash
./install.sh   # installs dependencies + seeds demo data
```

See [`INSTALL.md`](INSTALL.md) for full setup and usage instructions.

## Architecture

The repository contains 59 files of Full-stack app source, organised under `data/`, `kafkalens/`, `tests/`. The setup script (`install.sh`) installs runtime dependencies and loads a starter dataset so the app is immediately usable. Installation walkthrough: [`INSTALL.md`](INSTALL.md).

## Usage guide

A short walkthrough of the workflows the app is built for. Sign in with
`cenius@cenius.ai` / `cenius` first — every screen below is behind the sign-in wall.

### 1. Get the shape of the cluster — `/dashboard`

The four KPI cells answer "how big is this thing" in one glance: 12 topics, 44
partitions, 2,180 retained messages and the total consumer lag (2,109 messages behind).

Below them:

* **Falling behind** — the five consumer groups with the highest total lag, each row
  linking to that group's lag page. `checkout-service` sits at the top with 1,397.
* **Newest topics** — the most recently created topics with their replication-factor
  badges.
* **Retained messages by topic** — a dense table with a relative bar so the log
  composition is obvious without reading numbers.

### 2. Find a topic — `/topics`

The catalogue lists every topic with partition count, replication-factor badge, retained
messages and when it was created.

* Type `orders` in the filter box: the table narrows as you type (no page reload).
  Type something that matches nothing and the panel says so, names your search term and
  offers to clear it.
* Click **Partitions**, **Replication** or **Messages** to re-sort; the arrow shows the
  direction.

### 3. Inspect one topic — `/topics/orders.events`

_Full guide: [`USAGE.md`](USAGE.md)_

## FAQ

### What does it take to self-host Kafkalens Topic Browser?

`git clone` + `./install.sh` gets you a running instance — the install script provisions dependencies and demo data. Full steps live in [`INSTALL.md`](INSTALL.md); nothing external is needed to try it.

### Is white-labeling Kafkalens Topic Browser allowed?

Yes. You can edit the source directly under the MIT license, or [remix it on cenius.ai](https://cenius.ai/marketplace/p/kafkalens-topic-browser?ref=gh&utm_campaign=kafkalens-topic-browser-webapp) — the platform route grants full rebrand and relicense rights over your derivative.

### How is Kafkalens Topic Browser built technically?

Powered by Full-stack app. This repo is the real thing — full source, seed data, and all — ready to clone and start up. Highlights include create and delete topics.

### Is Kafkalens Topic Browser editable without a developer?

Describe what you want changed on [cenius.ai](https://cenius.ai/marketplace/p/kafkalens-topic-browser?ref=gh&utm_campaign=kafkalens-topic-browser-webapp) — no code editing needed; the platform produces a fresh build you can download and deploy.

### Can I use Kafkalens Topic Browser in a commercial project?

It is. Apache-2.0 licensing means you can build a product on it, sell it, or use it inside a company with no fees. Details: [LICENSE](LICENSE).

## License & rebranding

Released under the [Apache License 2.0](LICENSE) (© 2026 Cenius AI) — free for personal and commercial use. The Cenius name/logo are trademarks (see NOTICE).

**Need a customized version?** [Remix this app on cenius.ai](https://cenius.ai/marketplace/p/kafkalens-topic-browser?ref=gh&utm_campaign=kafkalens-topic-browser-webapp) — modifications made on the platform come with **full rebrand & relicense rights** over your derivative.

## Built with cenius.ai

This entire application — code, design, seeded demo data — was generated on **[cenius.ai](https://cenius.ai)** from a plain-English description.

- 🚀 [Build your own app on cenius.ai](https://cenius.ai)
- 🎛️ [Remix Kafkalens Topic Browser on the marketplace](https://cenius.ai/marketplace/p/kafkalens-topic-browser?ref=gh&utm_campaign=kafkalens-topic-browser-webapp) — open it in a workspace, prompt for changes, and ship your own version.

More open-source apps: [the Cenius-ai catalog](https://github.com/Cenius-ai) · [showcase index](https://github.com/Cenius-ai/showcase)
