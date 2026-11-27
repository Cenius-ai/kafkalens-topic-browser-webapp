"""Alternate entrypoint: `python3 main.py`.

Some launchers look for ``main.py`` where others look for ``app.py``. Both, and
``python3 -m kafkalens``, start exactly the same application.
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from kafkalens.app import app, main  # noqa: E402

if __name__ == "__main__":
    main()
