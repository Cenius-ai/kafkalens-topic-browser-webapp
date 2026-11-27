"""A tiny in-process sliding-window rate limiter for the sign-in endpoint.

Only failed attempts are recorded, so a legitimate user can sign in as often as they
like while a brute-force run is stopped quickly. Single-process deployment, so an
in-memory window per key is accurate and needs no external store. Keys are IP
addresses and identifiers; both are limited so neither a shared NAT nor a botnet
gets unlimited attempts against one account.
"""

from __future__ import annotations

import os
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Deque, Dict


def _limit_from_env(name: str, default: int) -> int:
    try:
        value = int(os.environ.get(name, str(default)))
    except ValueError:
        return default
    return max(1, value)


@dataclass
class SlidingWindowLimiter:
    limit: int
    window_seconds: int
    _hits: Dict[str, Deque[float]] = field(default_factory=dict)

    def _bucket(self, key: str, moment: float) -> Deque[float]:
        bucket = self._hits.setdefault(key, deque())
        cutoff = moment - self.window_seconds
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        return bucket

    def check(self, key: str, now: float | None = None) -> tuple[bool, int]:
        """Return ``(blocked, retry_after_seconds)`` without recording anything."""
        moment = time.monotonic() if now is None else now
        bucket = self._bucket(key, moment)
        if len(bucket) >= self.limit:
            retry_after = max(1, int(bucket[0] + self.window_seconds - moment) + 1)
            return True, retry_after
        return False, 0

    def record(self, key: str, now: float | None = None) -> None:
        moment = time.monotonic() if now is None else now
        self._bucket(key, moment).append(moment)
        if len(self._hits) > 4096:
            self._hits = {name: hits for name, hits in self._hits.items() if hits}

    def reset(self, key: str) -> None:
        self._hits.pop(key, None)


# Defaults: 10 failed attempts per IP and 6 per identifier in any 5-minute window.
IP_LIMITER = SlidingWindowLimiter(
    limit=_limit_from_env("KAFKALENS_LOGIN_IP_LIMIT", 10), window_seconds=300
)
IDENTIFIER_LIMITER = SlidingWindowLimiter(
    limit=_limit_from_env("KAFKALENS_LOGIN_IDENTIFIER_LIMIT", 6), window_seconds=300
)
