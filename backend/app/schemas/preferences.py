"""Learning preference schemas and the CAIE timing rules derived from them."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, computed_field, model_validator


class LearningPace(str, Enum):
    QUICK = "quick"
    BALANCED = "balanced"
    PATIENT = "patient"
    CUSTOM = "custom"


PACE_INTERVAL_SECONDS: dict[LearningPace, int] = {
    LearningPace.QUICK: 15,
    LearningPace.BALANCED: 45,
    LearningPace.PATIENT: 120,
}

MIN_THINKING_INTERVAL = 5
MAX_THINKING_INTERVAL = 300
MIN_PERMISSION_REQUESTS = 1
MAX_PERMISSION_REQUESTS = 3


class TimeoutBehavior(str, Enum):
    """What happens when T_max elapses without the learner asking for help.

    None of these options grants assistance: silence is never consent.
    """

    CONTINUE_WAITING = "continue_waiting"  # stay quiet, keep listening, stop asking
    SKIP_CONCEPT = "skip_concept"  # mark the concept for revision and move on
    PAUSE_SESSION = "pause_session"  # pause the session until the learner resumes
    AUTO_EXPLAIN = "auto_explain"  # automatically explain the concept after T_max


def max_wait_seconds(thinking_interval_seconds: int, permission_request_limit: int) -> int:
    """T_max = T_interval × (N + 1)."""
    return thinking_interval_seconds * (permission_request_limit + 1)


class LearningTimingSettings(BaseModel):
    """The subset of preferences that governs a learning session's timing."""

    model_config = ConfigDict(use_enum_values=False)

    learning_pace: LearningPace = LearningPace.BALANCED
    thinking_interval_seconds: int = Field(
        default=PACE_INTERVAL_SECONDS[LearningPace.BALANCED], ge=MIN_THINKING_INTERVAL, le=MAX_THINKING_INTERVAL
    )
    permission_request_limit: int = Field(default=2, ge=MIN_PERMISSION_REQUESTS, le=MAX_PERMISSION_REQUESTS)
    timeout_behavior: TimeoutBehavior = TimeoutBehavior.CONTINUE_WAITING

    @model_validator(mode="after")
    def _pace_matches_interval(self) -> LearningTimingSettings:
        preset = PACE_INTERVAL_SECONDS.get(self.learning_pace)
        if preset is not None and self.thinking_interval_seconds != preset:
            raise ValueError(
                f"thinking_interval_seconds must be {preset} for the '{self.learning_pace.value}' pace; "
                "use the 'custom' pace for other values"
            )
        return self

    @computed_field  # type: ignore[prop-decorator]
    @property
    def max_wait_seconds(self) -> int:
        return max_wait_seconds(self.thinking_interval_seconds, self.permission_request_limit)


class VoicePreferences(BaseModel):
    tts_enabled: bool = True
    voice_name: str | None = Field(default=None, max_length=120)
    speech_rate: float = Field(default=1.0, ge=0.5, le=2.0)
    spoken_consent_enabled: bool = True


class UserPreferences(LearningTimingSettings):
    preferred_language: str = Field(default="en-US", pattern=r"^[a-z]{2,3}(-[A-Z]{2})?$")
    voice: VoicePreferences = Field(default_factory=VoicePreferences)


class UpdatePreferencesRequest(UserPreferences):
    """PUT replaces the full preference document."""
