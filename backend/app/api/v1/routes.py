"""REST API v1. See docs/api.md for the full contract."""

from __future__ import annotations

from fastapi import APIRouter, status
from fastapi.responses import StreamingResponse

from app import __version__
from app.api.deps import ContainerDep, UserDep
from app.engines.listening.voice_providers import VoiceProviderError
from app.schemas.dashboard import AuthSessionResponse, DashboardResponse, DetailedHealthResponse
from app.schemas.events import SessionEvent, SessionEventType
from app.schemas.learning import (
    ActionResult,
    ConsentResult,
    ConsentSubmission,
    CreateSessionRequest,
    LearningReport,
    LearningSession,
    SessionSummary,
    SpeechResult,
    SpeechSubmission,
    TimelineResponse,
)
from app.schemas.preferences import LearningTimingSettings, UpdatePreferencesRequest, UserPreferences
from app.schemas.topics import TopicDetail, TopicSummary
from app.schemas.voice import STTTokenRequest, STTTokenResponse, TTSSynthesisRequest, VoiceCapabilitiesResponse

router = APIRouter()


# ---- Health ------------------------------------------------------------------------


@router.get("/health", response_model=DetailedHealthResponse, tags=["health"])
async def health(container: ContainerDep) -> DetailedHealthResponse:
    s = container.settings
    db_ok = await container.repo.ping()
    return DetailedHealthResponse(
        status="ok",
        service=s.app_name,
        version=__version__,
        environment=s.environment.value,
        database_backend=container.repo.name,
        ai_provider=container.provider.name,
        ai_model=container.provider.model,
        auth_mode=s.auth_mode.value,
        checks={
            "database": "ok" if db_ok else "unreachable",
            "ai": "configured" if container.provider.name != "mock" else "not_configured (deterministic fallback active)",
            "supabase_auth": "configured" if s.supabase_url else "not_configured",
            "voice_tts": container.voice.tts.name if container.voice.tts.is_configured else "browser_fallback",
            "voice_stt": container.voice.stt.name if container.voice.stt.is_configured else "browser_fallback",
        },
    )


# ---- Auth ------------------------------------------------------------------------------


@router.post("/auth/session", response_model=AuthSessionResponse, tags=["auth"])
async def auth_session(user: UserDep, container: ContainerDep) -> AuthSessionResponse:
    """Validate the caller's access token and ensure their user record exists."""
    return AuthSessionResponse(
        user_id=user.id,
        email=user.email,
        display_name=user.display_name,
        auth_mode=container.settings.auth_mode.value,
        is_development_user=user.is_development_user,
    )


# ---- Preferences ---------------------------------------------------------------------------


@router.get("/preferences", response_model=UserPreferences, tags=["preferences"])
async def get_preferences(user: UserDep, container: ContainerDep) -> UserPreferences:
    return await container.preferences.get(user)


@router.put("/preferences", response_model=UserPreferences, tags=["preferences"])
async def put_preferences(body: UpdatePreferencesRequest, user: UserDep, container: ContainerDep) -> UserPreferences:
    return await container.preferences.put(user, body)


# ---- Topics ---------------------------------------------------------------------------------


@router.get("/topics", response_model=list[TopicSummary], tags=["topics"])
async def list_topics(container: ContainerDep) -> list[TopicSummary]:
    return container.topics.list()


@router.get("/topics/{topic_id}", response_model=TopicDetail, tags=["topics"])
async def get_topic(topic_id: str, container: ContainerDep) -> TopicDetail:
    return container.topics.get(topic_id)


# ---- Learning sessions ------------------------------------------------------------------------


@router.post("/learning/sessions", response_model=LearningSession, status_code=status.HTTP_201_CREATED, tags=["learning"])
async def create_session(body: CreateSessionRequest, user: UserDep, container: ContainerDep) -> LearningSession:
    settings = body.settings or await container.preferences.get(user)
    timing = LearningTimingSettings.model_validate(settings.model_dump(include=set(LearningTimingSettings.model_fields)))
    return await container.orchestrator.create_session(user, body.topic_id, timing)


@router.get("/learning/sessions", response_model=list[SessionSummary], tags=["learning"])
async def list_sessions(user: UserDep, container: ContainerDep) -> list[SessionSummary]:
    return await container.dashboard.list_sessions(user)


@router.get("/learning/sessions/{session_id}", response_model=LearningSession, tags=["learning"])
async def get_session(session_id: str, user: UserDep, container: ContainerDep) -> LearningSession:
    return await container.orchestrator.get_session(user, session_id)


@router.post("/learning/sessions/{session_id}/speech", response_model=SpeechResult, tags=["learning"])
async def submit_speech(session_id: str, body: SpeechSubmission, user: UserDep, container: ContainerDep) -> SpeechResult:
    container.speech_limiter.check(user.id)
    return await container.orchestrator.submit_speech(user, session_id, body)


@router.post("/learning/sessions/{session_id}/pause", response_model=ActionResult, tags=["learning"])
async def pause_session(session_id: str, user: UserDep, container: ContainerDep) -> ActionResult:
    return await container.orchestrator.pause(user, session_id)


@router.post("/learning/sessions/{session_id}/resume", response_model=ActionResult, tags=["learning"])
async def resume_session(session_id: str, user: UserDep, container: ContainerDep) -> ActionResult:
    return await container.orchestrator.resume(user, session_id)


@router.post("/learning/sessions/{session_id}/complete", response_model=ActionResult, tags=["learning"])
async def complete_session(session_id: str, user: UserDep, container: ContainerDep) -> ActionResult:
    result = await container.orchestrator.complete(user, session_id)
    await container.reports.build(user, session_id, persist_mastery=True)
    return result


@router.post("/learning/sessions/{session_id}/consent", response_model=ConsentResult, tags=["learning"])
async def submit_consent(session_id: str, body: ConsentSubmission, user: UserDep, container: ContainerDep) -> ConsentResult:
    return await container.orchestrator.submit_consent(user, session_id, body)


@router.get("/learning/sessions/{session_id}/timeline", response_model=TimelineResponse, tags=["learning"])
async def get_timeline(session_id: str, user: UserDep, container: ContainerDep) -> TimelineResponse:
    await container.orchestrator.runtime_for(user, session_id)  # ownership check
    records = await container.repo.list_events(session_id, user.id)
    return TimelineResponse(
        session_id=session_id,
        events=[
            SessionEvent(
                id=r.id, type=SessionEventType(r.type), session_id=r.session_id, occurred_at=r.occurred_at, payload=r.payload
            )
            for r in records
        ],
    )


@router.get("/learning/sessions/{session_id}/report", response_model=LearningReport, tags=["learning"])
async def get_report(session_id: str, user: UserDep, container: ContainerDep) -> LearningReport:
    return await container.reports.build(user, session_id)


# ---- Dashboard --------------------------------------------------------------------------------


@router.get("/dashboard", response_model=DashboardResponse, tags=["dashboard"])
async def get_dashboard(user: UserDep, container: ContainerDep) -> DashboardResponse:
    return await container.dashboard.build(user)


# ---- Voice ------------------------------------------------------------------------------------


@router.get("/voice/capabilities", response_model=VoiceCapabilitiesResponse, tags=["voice"])
async def get_voice_capabilities(user: UserDep, container: ContainerDep) -> VoiceCapabilitiesResponse:
    del user
    return container.voice.capabilities()


@router.post("/voice/tts", tags=["voice"])
async def synthesize_speech(body: TTSSynthesisRequest, user: UserDep, container: ContainerDep) -> StreamingResponse:
    container.voice_limiter.check(user.id)
    stream = container.voice.tts.synthesize_stream(
        body.text,
        language=body.language,
        voice=body.voice_id,
        rate=body.speech_rate,
    )
    # Prime the first chunk before returning StreamingResponse so provider/auth errors
    # surface as clean JSON AppError responses rather than mid-stream failures.
    try:
        first_chunk = await anext(stream, b"")
    except VoiceProviderError:
        raise

    async def body_iter():
        if first_chunk:
            yield first_chunk
        async for chunk in stream:
            yield chunk

    return StreamingResponse(
        body_iter(),
        media_type="audio/mpeg",
        headers={"Cache-Control": "no-store", "X-Voice-Provider": container.voice.tts.name},
    )


@router.post("/voice/stt/token", response_model=STTTokenResponse, tags=["voice"])
async def create_stt_token(body: STTTokenRequest, user: UserDep, container: ContainerDep) -> STTTokenResponse:
    container.voice_limiter.check(user.id)
    return await container.voice.stt.create_realtime_token(body.language)
