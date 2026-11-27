#!/usr/bin/env bash
# Kafkalens Topic Browser — one-shot setup.
#
# Installs the project's Python dependencies, then creates and seeds the SQLite
# cluster model. It never starts the web server (that is `python3 -m kafkalens`)
# and it is safe to re-run: the seed skips an already-populated database.
set -euo pipefail
cd "$(dirname "$0")"

PYTHON_BIN="${PYTHON_BIN:-python3}"

echo "==> Checking interpreter"
"$PYTHON_BIN" - <<'PY'
import sys

if sys.version_info < (3, 11):
    raise SystemExit(f"Python 3.11+ is required, found {sys.version.split()[0]}")
print(f"    python {sys.version.split()[0]}")
PY

echo "==> Installing Python dependencies"
"$PYTHON_BIN" -m pip install --upgrade pip setuptools wheel
"$PYTHON_BIN" -m pip install -r requirements.txt

echo "==> Verifying the app imports"
"$PYTHON_BIN" -c "import kafkalens.app" || {
  echo "kafkalens failed to import — check requirements.txt" >&2
  exit 1
}

echo "==> Creating and seeding the demo cluster"
"$PYTHON_BIN" -m kafkalens.seed

cat <<'MSG'

Setup complete.

  Start the app : python3 -m kafkalens   (http://localhost:8000)
  Sign in with  : cenius@cenius.ai / cenius
  Run the tests : python3 -m pytest

MSG
