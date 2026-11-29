from datetime import timedelta

import pytest
from pydantic import ValidationError

from app.engines.intervention.recall_timer import RecallTimer
from app.schemas.preferences import LearningPace, LearningTimingSettings, UserPreferences, max_wait_seconds


@pytest.mark.parametrize(
    ("interval", "limit", "expected"),
    [(15, 1, 30), (15, 2, 45), (45, 2, 135), (120, 3, 480)],
    ids=["quick+1", "quick+2", "balanced+2", "patient+3"],
)
def test_t_max_formula(interval, limit, expected):
    assert max_wait_seconds(interval, limit) == expected


def test_defaults_are_balanced_two_requests():
    prefs = UserPreferences()
    assert prefs.learning_pace == LearningPace.BALANCED
    assert prefs.thinking_interval_seconds == 45
    assert prefs.max_wait_seconds == 135


def test_preset_pace_must_match_interval():
    with pytest.raises(ValidationError, match="must be 15"):
        LearningTimingSettings(learning_pace="quick", thinking_interval_seconds=20)


@pytest.mark.parametrize("interval", [4, 301])
def test_custom_interval_bounds(interval):
    with pytest.raises(ValidationError):
        LearningTimingSettings(learning_pace="custom", thinking_interval_seconds=interval)


@pytest.mark.parametrize("limit", [0, 4])
def test_permission_limit_bounds(limit):
    with pytest.raises(ValidationError):
        LearningTimingSettings(permission_request_limit=limit)


def test_custom_pace_accepts_any_valid_interval():
    s = LearningTimingSettings(learning_pace="custom", thinking_interval_seconds=77, permission_request_limit=3)
    assert s.max_wait_seconds == 308


def test_invalid_language_rejected():
    with pytest.raises(ValidationError):
        UserPreferences(preferred_language="english")


def test_timer_checkpoints(clock):
    timer = RecallTimer(started_at=clock(), thinking_interval_seconds=15, permission_request_limit=2)
    assert timer.max_wait_seconds == 45
    assert timer.requests_due(clock.now + timedelta(seconds=14.9)) == 0
    assert timer.requests_due(clock.now + timedelta(seconds=15)) == 1
    assert timer.requests_due(clock.now + timedelta(seconds=31)) == 2
    assert timer.requests_due(clock.now + timedelta(seconds=999)) == 2  # never exceeds N
    assert timer.next_request_in(clock.now + timedelta(seconds=10), attempts_made=0) == pytest.approx(5)
    assert timer.next_request_in(clock.now, attempts_made=2) is None
    assert not timer.timed_out(clock.now + timedelta(seconds=44.9))
    assert timer.timed_out(clock.now + timedelta(seconds=45))
    assert timer.remaining(clock.now + timedelta(seconds=40)) == pytest.approx(5)


def test_timer_rejects_invalid_interval(clock):
    with pytest.raises(ValueError):
        RecallTimer(started_at=clock(), thinking_interval_seconds=0, permission_request_limit=1)
