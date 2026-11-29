"""Learner speaking-time accounting.

Measures how long the learner actually spoke, from voice-activity start/end
signals. This is the basis of the dashboard's "minutes explaining" figure, and
it is deliberately *not* the session's wall-clock duration: time spent
thinking, listening to Explanix, or with the tab left open does not count.

Rules (all covered by tests):

* A segment opens on the first ``start`` and closes on ``stop``. Repeated
  starts while a segment is open are ignored, so overlapping or duplicated
  start signals never double-count.
* A ``stop`` with no open segment adds nothing.
* A single segment is capped at ``MAX_SEGMENT_SECONDS``. Voice-activity
  detection can miss an end signal (tab closed, network drop); the cap bounds
  the damage instead of letting an abandoned segment grow without limit.
* Pure with respect to time: callers pass ``now``.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

MAX_SEGMENT_SECONDS = 120.0


@dataclass(slots=True)
class SpeakingClock:
    started_at: datetime | None = None

    @property
    def open(self) -> bool:
        return self.started_at is not None

    def start(self, now: datetime) -> None:
        if self.started_at is None:
            self.started_at = now

    def stop(self, now: datetime) -> float:
        """Close the open segment and return its length in seconds (0 if none)."""
        if self.started_at is None:
            return 0.0
        seconds = (now - self.started_at).total_seconds()
        self.started_at = None
        return min(max(0.0, seconds), MAX_SEGMENT_SECONDS)
