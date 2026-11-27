"""Alternate entrypoint: `python3 server.py`.

Same application as ``python3 app.py`` and ``python3 -m kafkalens``.
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from kafkalens.app import app, main  # noqa: E402

if __name__ == "__main__":
    main()
