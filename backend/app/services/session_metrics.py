"""Time metrics for persisted learning sessions.

Two different quantities, deliberately kept apart:

* **Active session duration**: wall-clock time the session was open and not
  paused. For a session that is not completed, it is measured up to the last
  recorded activity (pause time, or the last update), *not* up to "now", so a
  session left open in a forgotten tab does not keep growing.
* **Speaking time** (``SessionRecord.speaking_seconds``): how long the learner
  actually spoke, from voice-activity start/end signals. This is the figure
  behind "minutes explaining"; thinking, listening to Explanix and idle time
  are excluded by construction. Typed explanations are not speaking time.
"""

from __future__ import annotations

from app.models.records import SessionRecord


def active_duration_seconds(session: SessionRecord) -> float:
    end = session.ended_at or session.paused_at or session.updated_at
    seconds = (end - session.started_at).total_seconds() - session.paused_seconds
    return max(0.0, round(seconds, 1))


def speaking_seconds(session: SessionRecord) -> float:
    return max(0.0, round(session.speaking_seconds, 1))
