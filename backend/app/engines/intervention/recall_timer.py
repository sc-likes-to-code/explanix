"""Deterministic recall timer.

For a recall episode that started at ``t0``::

    consent checkpoints at  t0 + T_interval × k   for k = 1..N
    timeout at              t0 + T_max,  T_max = T_interval × (N + 1)

The timer never reads the wall clock itself: callers pass ``now``. That makes
every CAIE timing rule unit-testable without sleeping.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from app.schemas.preferences import max_wait_seconds


@dataclass(frozen=True, slots=True)
class RecallTimer:
    started_at: datetime
    thinking_interval_seconds: int
    permission_request_limit: int
    # Seconds spent paused during this episode; excluded from elapsed time.
    paused_seconds: float = 0.0

    def __post_init__(self) -> None:
        if self.thinking_interval_seconds <= 0:
            raise ValueError("thinking_interval_seconds must be positive")
        if self.permission_request_limit < 0:
            raise ValueError("permission_request_limit must be >= 0")

    @property
    def max_wait_seconds(self) -> int:
        return max_wait_seconds(self.thinking_interval_seconds, self.permission_request_limit)

    def elapsed(self, now: datetime) -> float:
        return max(0.0, (now - self.started_at).total_seconds() - self.paused_seconds)

    def requests_due(self, now: datetime) -> int:
        """How many consent requests should have been made by ``now`` (0..N)."""
        due = int(self.elapsed(now) // self.thinking_interval_seconds)
        return min(due, self.permission_request_limit)

    def next_request_in(self, now: datetime, attempts_made: int) -> float | None:
        """Seconds until the next consent checkpoint, or None if no requests remain."""
        if attempts_made >= self.permission_request_limit:
            return None
        checkpoint = self.thinking_interval_seconds * (attempts_made + 1)
        return max(0.0, checkpoint - self.elapsed(now))

    def remaining(self, now: datetime) -> float:
        return max(0.0, self.max_wait_seconds - self.elapsed(now))

    def timed_out(self, now: datetime) -> bool:
        return self.elapsed(now) >= self.max_wait_seconds
