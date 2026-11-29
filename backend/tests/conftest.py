"""Shared fixtures. All tests here use explicit test doubles — no network.

Live integration tests (real Gemini / Supabase) live in tests/live and are
skipped unless credentials are present; run them with ``pytest -m live``.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.ai.provider import MockProvider
from app.core.config import Settings
from app.core.container import build_container
from app.database.memory_repository import InMemoryRepository
from app.main import create_app
from app.schemas.preferences import LearningPace, LearningTimingSettings, TimeoutBehavior


class FakeClock:
    def __init__(self, start: datetime | None = None) -> None:
        self.now = start or datetime(2026, 11, 29, 10, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: float) -> datetime:
        self.now += timedelta(seconds=seconds)
        return self.now


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def settings() -> Settings:
    return Settings(_env_file=None, environment="test", auth_mode="development", gemini_api_key=None, supabase_url=None)


@pytest.fixture
def quick_settings() -> LearningTimingSettings:
    return LearningTimingSettings(learning_pace=LearningPace.QUICK, thinking_interval_seconds=15, permission_request_limit=2)


@pytest.fixture
def container(settings: Settings, clock: FakeClock):
    return build_container(settings, repo=InMemoryRepository(), provider=MockProvider(), clock=clock)


@pytest.fixture
def client(settings: Settings, container):
    app = create_app(settings=settings, container=container)
    with TestClient(app) as c:
        yield c


def timing(pace: str = "quick", interval: int = 15, limit: int = 2, timeout: str = "continue_waiting") -> LearningTimingSettings:
    return LearningTimingSettings(
        learning_pace=LearningPace(pace),
        thinking_interval_seconds=interval,
        permission_request_limit=limit,
        timeout_behavior=TimeoutBehavior(timeout),
    )
