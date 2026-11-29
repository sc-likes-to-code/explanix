"""Application container: builds and holds long-lived services.

Created once in the app lifespan and stored on ``app.state.container``.
Tests build their own container with test doubles.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.ai import ReasoningService, build_provider
from app.ai.provider import LLMProvider
from app.core.config import Settings
from app.core.rate_limit import RateLimiter
from app.database import Repository, build_repository
from app.engines.evaluation.evaluation_engine import AIEvaluator, EvaluationEngine
from app.engines.listening.voice_providers import VoiceServiceBundle, build_voice_providers
from app.engines.scaffolding.scaffolding_engine import ScaffoldingEngine
from app.orchestrator.event_bus import EventBus
from app.orchestrator.session_orchestrator import Clock, SessionOrchestrator, utcnow
from app.services.dashboard_service import DashboardService
from app.services.preference_service import PreferenceService
from app.services.report_service import ReportService
from app.services.topic_service import TopicService


@dataclass
class Container:
    settings: Settings
    repo: Repository
    provider: LLMProvider
    topics: TopicService
    preferences: PreferenceService
    orchestrator: SessionOrchestrator
    reports: ReportService
    dashboard: DashboardService
    bus: EventBus
    speech_limiter: RateLimiter
    voice: VoiceServiceBundle
    voice_limiter: RateLimiter


def build_container(
    settings: Settings,
    *,
    repo: Repository | None = None,
    provider: LLMProvider | None = None,
    voice: VoiceServiceBundle | None = None,
    clock: Clock = utcnow,
) -> Container:
    repo = repo or build_repository(settings)
    provider = provider or build_provider(settings)
    topics = TopicService.from_directory()
    reasoning = ReasoningService(provider)
    bus = EventBus()
    evaluation = EvaluationEngine(primary=AIEvaluator(reasoning) if reasoning.available else None)
    orchestrator = SessionOrchestrator(
        repo=repo,
        topics=topics,
        evaluation=evaluation,
        scaffolding=ScaffoldingEngine(reasoning),
        bus=bus,
        clock=clock,
    )
    return Container(
        settings=settings,
        repo=repo,
        provider=provider,
        topics=topics,
        preferences=PreferenceService(repo),
        orchestrator=orchestrator,
        reports=ReportService(repo, topics),
        dashboard=DashboardService(repo, topics),
        bus=bus,
        speech_limiter=RateLimiter(settings.rate_limit_speech_per_minute, 60),
        voice=voice or build_voice_providers(settings),
        voice_limiter=RateLimiter(settings.rate_limit_voice_per_minute, 60),
    )
