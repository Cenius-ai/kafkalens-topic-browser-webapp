# Install and run Kafkalens Topic Browser

Everything here runs as an unprivileged user. No system packages are installed by the
scripts — only the Python packages listed in `requirements.txt`.

## Prerequisites

* **Python 3.11 or newer** (`python3 --version`)
* `pip` for that interpreter (`python3 -m pip --version`)
* A writable checkout directory (the app creates `./data/kafkalens.db` on first run)
* About 50 MB of disk for the interpreter packages, the app and the seeded database

SQLite ships with CPython, so there is no database server to install or start.

## 1. Set up the project (dependencies + database + demo data)

```bash
sh install.sh
```

This script:

1. checks the interpreter version,
2. upgrades `pip`, `setuptools` and `wheel`,
3. installs `requirements.txt`,
4. imports `kafkalens.app` to prove the install is complete,
5. creates `data/kafkalens.db` and seeds 1 demo user, 12 topics, 44 partitions,
   2,180 messages, 6 consumer groups and 168 lag samples.

It exits when it is done and never starts the web server. It is safe to re-run: an
already-seeded database is detected and left alone.

### Doing it by hand

```bash
python3 -m pip install --upgrade pip setuptools wheel
python3 -m pip install -r requirements.txt
python3 -m kafkalens.seed            # add --reset to wipe and rebuild the dataset
```

## 2. Start the server

```bash
python3 app.py            # or: python3 -m kafkalens — both start the same app
```

Both commands are equivalent; `app.py` at the project root is a thin entrypoint over the
`kafkalens` package (`python3 kafkalens/app.py` works as well). The app binds `0.0.0.0` on
`$PORT` (default `8000`) and prints the address it bound:

```
Kafkalens Topic Browser listening on http://0.0.0.0:8000
```

Open <http://localhost:8000>. You are redirected to `/login`; sign in with
`cenius@cenius.ai` / `cenius` (also printed on the sign-in card, with a one-click
**Use demo account** button).

If the database file is missing on boot, the app creates and seeds it automatically, so a
bare `python3 app.py` on a fresh checkout is also a complete first run. No environment
variable has to be set: every setting has a working default.

## 3. Run the tests

```bash
python3 -m pytest
```

The suite starts its own instance against a temporary SQLite file and needs no network.

## Configuration

Copy `.env.example` to `.env` to override defaults (the app reads plain environment
variables, so `export PORT=9000` works just as well):

| Variable | Default | Purpose |
|----------|---------|---------|
| `PORT` | `8000` | HTTP port to bind |
| `HOST` | `0.0.0.0` | Bind interface |
| `KAFKALENS_DB` | `./data/kafkalens.db` | SQLite file for the modelled cluster |
| `KAFKALENS_SESSION_HOURS` | `12` | Sign-in session lifetime |
| `KAFKALENS_COOKIE_SECURE` | `false` | Set `true` only when serving over HTTPS |
| `KAFKALENS_LOGIN_IP_LIMIT` | `10` | Failed sign-ins per IP per 5 minutes |
| `KAFKALENS_LOGIN_IDENTIFIER_LIMIT` | `6` | Failed sign-ins per account per 5 minutes |

Never enable `KAFKALENS_COOKIE_SECURE` on a plain-HTTP host: the browser will refuse to
store the cookie and sign-in will appear to fail.

## Troubleshooting

* **`Address already in use`** — another process holds the port; run with
  `PORT=8001 python3 -m kafkalens` or stop the other process.
* **Sign-in bounces back to `/login`** — check that `KAFKALENS_COOKIE_SECURE` is `false`
  on http, and that cookies are enabled in the browser.
* **Empty screens** — the database exists but has no rows: run
  `python3 -m kafkalens.seed --reset`.
* **`ModuleNotFoundError`** — re-run `sh install.sh`; every runtime import is declared in
  `requirements.txt`.
