"""In-process sliding-window rate limiter.

This is deliberately simple: it is correct for a single backend instance
(the hackathon deployment on Render). For multiple instances, replace the
store with Redis behind the same ``RateLimiter.check`` interface.
"""

from __future__ import annotations

import time
from collections import defaultdict, deque
from collections.abc import Callable
from threading import Lock

from app.core.errors import RateLimitedError


class RateLimiter:
    def __init__(self, limit: int, window_seconds: float, clock: Callable[[], float] = time.monotonic) -> None:
        self.limit = limit
        self.window = window_seconds
        self._clock = clock
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check(self, key: str) -> None:
        now = self._clock()
        with self._lock:
            hits = self._hits[key]
            while hits and now - hits[0] >= self.window:
                hits.popleft()
            if len(hits) >= self.limit:
                retry_after = round(self.window - (now - hits[0]), 1)
                raise RateLimitedError("Too many requests", details={"retry_after_seconds": retry_after})
            hits.append(now)
