"""Kafkalens Topic Browser — root entrypoint.

Three launch shapes must all work on a bare checkout, with no `.env` values
injected and no database provisioned:

    python3 app.py            # this file (plain-script convention)
    python3 -m kafkalens      # the package entrypoint (documented in the README)
    python3 kafkalens/app.py  # the module file executed directly

Whichever one runs, the app creates its schema, seeds the demo cluster and binds
0.0.0.0:$PORT (default 8000).
"""

from __future__ import annotations

import os
import sys

# Running as a plain script puts this file's directory on sys.path already, but be
# explicit so a launcher that changes cwd still resolves the package.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from kafkalens.app import app, main  # noqa: E402  (import after the path fix)

if __name__ == "__main__":
    main()
