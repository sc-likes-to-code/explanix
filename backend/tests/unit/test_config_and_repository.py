"""Configuration validation and the Supabase repository (against an HTTP test double)."""

import json

import httpx
import pytest
from pydantic import ValidationError

from app.core.config import AIProvider, DatabaseBackend, Settings
from app.core.errors import UpstreamError
from app.database.supabase_repository import SupabaseRepository
from app.models.records import SessionRecord


def test_auto_detects_backends_without_credentials():
    s = Settings(_env_file=None, gemini_api_key=None, supabase_url=None)
    assert s.database_backend == DatabaseBackend.MEMORY
    assert s.ai_provider == AIProvider.MOCK


def test_blank_env_strings_treated_as_unset():
    s = Settings(
        _env_file=None,
        database_backend="",
        ai_provider="",
        gemini_api_key="",
        supabase_url="",
        supabase_service_role_key="",
        elevenlabs_api_key=" ",
    )
    assert s.database_backend == DatabaseBackend.MEMORY
    assert s.ai_provider == AIProvider.MOCK
    assert s.gemini_api_key is None
    assert s.elevenlabs_api_key is None


def test_auto_detects_backends_with_credentials():
    s = Settings(_env_file=None, gemini_api_key="k", supabase_url="https://x.supabase.co/", supabase_service_role_key="srk")
    assert s.database_backend == DatabaseBackend.SUPABASE
    assert s.ai_provider == AIProvider.GEMINI
    assert s.supabase_url == "https://x.supabase.co"


@pytest.mark.parametrize(
    "overrides",
    [
        {"environment": "production", "auth_mode": "development"},
        {"environment": "production", "auth_mode": "supabase", "supabase_url": "https://x.supabase.co"},  # memory db in prod
        {"ai_provider": "gemini", "gemini_api_key": None},
        {"database_backend": "supabase"},
    ],
)
def test_invalid_configuration_rejected(overrides):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **overrides)


def test_cors_origins_parsed():
    s = Settings(_env_file=None, cors_origins="http://a.com, https://b.com")
    assert s.cors_origin_list == ["http://a.com", "https://b.com"]


U1 = "6f1c2d4e-0000-4000-8000-0000000000a1"


async def test_supabase_repository_scopes_queries_by_user():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.method == "GET":
            return httpx.Response(200, json=[])
        return httpx.Response(201)

    repo = SupabaseRepository("https://x.supabase.co", "service-key", transport=httpx.MockTransport(handler))
    record = SessionRecord(
        user_id=U1,
        topic_id="t",
        learning_pace="quick",
        thinking_interval_seconds=15,
        permission_request_limit=1,
        timeout_behavior="continue_waiting",
    )
    await repo.create_session(record)
    assert await repo.get_session(record.id, U1) is None
    await repo.update_session(record)

    insert, select, patch = seen
    assert insert.url.path == "/rest/v1/learning_sessions"
    assert json.loads(insert.content)[0]["user_id"] == U1
    assert insert.headers["apikey"] == "service-key"
    assert select.url.params["user_id"] == f"eq.{U1}" and select.url.params["id"] == f"eq.{record.id}"
    assert patch.method == "PATCH" and patch.url.params["user_id"] == f"eq.{U1}"
    await repo.close()


async def test_supabase_repository_errors_are_safe():
    repo = SupabaseRepository(
        "https://x.supabase.co", "k", transport=httpx.MockTransport(lambda r: httpx.Response(500, text="secret internals"))
    )
    with pytest.raises(UpstreamError) as exc:
        await repo.list_sessions("u1")
    assert "secret" not in exc.value.message
    assert await repo.ping() is False
    await repo.close()


async def test_supabase_get_session_with_malformed_id_returns_none_without_a_request():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(400, json={"code": "22P02", "message": "invalid input syntax for type uuid"})

    repo = SupabaseRepository("https://x.supabase.co", "k", transport=httpx.MockTransport(handler))
    assert await repo.get_session("not-a-uuid", "00000000-0000-4000-8000-000000000001") is None
    assert seen == []
    await repo.close()
