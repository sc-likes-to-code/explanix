"""Supabase (PostgREST) repository.

Uses PostgREST over HTTPS with the service-role key instead of the
supabase-py client: it is one fewer dependency, fully async via httpx, and
easy to test with ``httpx.MockTransport``.

SECURITY: the service-role key bypasses RLS. Every read below filters on
``user_id`` explicitly. Never construct this class in code reachable from
the frontend, and never return the key in any response or log.
"""

from __future__ import annotations

from typing import Any, TypeVar
from uuid import UUID

import httpx
from pydantic import BaseModel

from app.core.errors import UpstreamError
from app.core.logging import get_logger
from app.models.records import (
    InterventionEventRecord,
    MasteryRecord,
    MessageRecord,
    MisconceptionRecord,
    PreferencesRecord,
    RecallEpisodeRecord,
    SessionConceptRecord,
    SessionEventRecord,
    SessionRecord,
    UserRecord,
)

logger = get_logger(__name__)
M = TypeVar("M", bound=BaseModel)


def _is_uuid(value: str) -> bool:
    try:
        UUID(value)
    except (ValueError, TypeError, AttributeError):
        return False
    return True


class SupabaseRepository:
    name = "supabase"

    def __init__(self, url: str, service_role_key: str, *, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._client = httpx.AsyncClient(
            base_url=f"{url.rstrip('/')}/rest/v1",
            headers={
                "apikey": service_role_key,
                "Authorization": f"Bearer {service_role_key}",
                "Content-Type": "application/json",
            },
            timeout=10.0,
            transport=transport,
        )

    # ---- low-level helpers -------------------------------------------------------

    async def _request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        try:
            response = await self._client.request(method, path, **kwargs)
        except httpx.HTTPError as exc:
            logger.warning("supabase_unreachable", extra={"path": path, "error": type(exc).__name__})
            raise UpstreamError("Database is unreachable") from exc
        if response.status_code >= 400:
            logger.warning("supabase_error", extra={"path": path, "status": response.status_code, "body": response.text[:300]})
            raise UpstreamError("Database request failed")
        return response

    async def _upsert(self, table: str, rows: list[BaseModel], on_conflict: str | None = None) -> None:
        if not rows:
            return
        params = {"on_conflict": on_conflict} if on_conflict else None
        await self._request(
            "POST",
            f"/{table}",
            params=params,
            json=[row.model_dump(mode="json") for row in rows],
            headers={"Prefer": "resolution=merge-duplicates,return=minimal"},
        )

    async def _insert(self, table: str, rows: list[BaseModel]) -> None:
        if rows:
            await self._request(
                "POST", f"/{table}", json=[r.model_dump(mode="json") for r in rows], headers={"Prefer": "return=minimal"}
            )

    async def _select(
        self, table: str, model: type[M], filters: dict[str, str], order: str | None = None, limit: int | None = None
    ) -> list[M]:
        params: dict[str, str] = {"select": "*", **{k: f"eq.{v}" for k, v in filters.items()}}
        if order:
            params["order"] = order
        if limit:
            params["limit"] = str(limit)
        response = await self._request("GET", f"/{table}", params=params)
        return [model.model_validate(row) for row in response.json()]

    # ---- users & preferences -----------------------------------------------------

    async def upsert_user(self, user: UserRecord) -> UserRecord:
        await self._upsert("users", [user], on_conflict="id")
        return user

    async def get_preferences(self, user_id: str) -> PreferencesRecord | None:
        rows = await self._select("user_preferences", PreferencesRecord, {"user_id": user_id}, limit=1)
        return rows[0] if rows else None

    async def put_preferences(self, prefs: PreferencesRecord) -> PreferencesRecord:
        await self._upsert("user_preferences", [prefs], on_conflict="user_id")
        return prefs

    # ---- sessions -------------------------------------------------------------------

    async def create_session(self, session: SessionRecord) -> SessionRecord:
        await self._insert("learning_sessions", [session])
        return session

    async def get_session(self, session_id: str, user_id: str) -> SessionRecord | None:
        # Ids are uuid columns: PostgREST answers a malformed one with 400, which would
        # surface as a 502. A non-UUID id simply names no session (404 upstream).
        if not (_is_uuid(session_id) and _is_uuid(user_id)):
            return None
        rows = await self._select("learning_sessions", SessionRecord, {"id": session_id, "user_id": user_id}, limit=1)
        return rows[0] if rows else None

    async def update_session(self, session: SessionRecord) -> SessionRecord:
        await self._request(
            "PATCH",
            "/learning_sessions",
            params={"id": f"eq.{session.id}", "user_id": f"eq.{session.user_id}"},
            json=session.model_dump(mode="json", exclude={"id", "user_id", "created_at"}),
            headers={"Prefer": "return=minimal"},
        )
        return session

    async def list_sessions(self, user_id: str, limit: int = 20) -> list[SessionRecord]:
        return await self._select("learning_sessions", SessionRecord, {"user_id": user_id}, order="started_at.desc", limit=limit)

    async def upsert_session_concepts(self, concepts: list[SessionConceptRecord]) -> None:
        await self._upsert("session_concepts", concepts, on_conflict="session_id,concept_id")

    async def list_session_concepts(self, session_id: str, user_id: str) -> list[SessionConceptRecord]:
        return await self._select("session_concepts", SessionConceptRecord, {"session_id": session_id, "user_id": user_id})

    # ---- CAIE records -----------------------------------------------------------------

    async def upsert_recall_episode(self, episode: RecallEpisodeRecord) -> None:
        await self._upsert("recall_episodes", [episode], on_conflict="id")

    async def add_intervention_event(self, event: InterventionEventRecord) -> None:
        await self._insert("intervention_events", [event])

    async def list_intervention_events(self, session_id: str, user_id: str) -> list[InterventionEventRecord]:
        return await self._select(
            "intervention_events",
            InterventionEventRecord,
            {"session_id": session_id, "user_id": user_id},
            order="occurred_at.asc",
        )

    async def upsert_misconception(self, item: MisconceptionRecord) -> None:
        await self._upsert("misconceptions", [item], on_conflict="session_id,misconception_key")

    async def list_misconceptions(self, session_id: str, user_id: str) -> list[MisconceptionRecord]:
        return await self._select("misconceptions", MisconceptionRecord, {"session_id": session_id, "user_id": user_id})

    async def upsert_mastery(self, item: MasteryRecord) -> None:
        existing = await self._select(
            "mastery_records",
            MasteryRecord,
            {"user_id": item.user_id, "topic_id": item.topic_id, "concept_id": item.concept_id},
            limit=1,
        )
        if existing:
            item = item.model_copy(update={"id": existing[0].id, "sessions_count": existing[0].sessions_count + 1})
        await self._upsert("mastery_records", [item], on_conflict="user_id,topic_id,concept_id")

    async def list_mastery(self, user_id: str) -> list[MasteryRecord]:
        return await self._select("mastery_records", MasteryRecord, {"user_id": user_id})

    # ---- conversation & events --------------------------------------------------------

    async def add_message(self, message: MessageRecord) -> None:
        await self._insert("conversation_messages", [message])

    async def list_messages(self, session_id: str, user_id: str) -> list[MessageRecord]:
        return await self._select(
            "conversation_messages", MessageRecord, {"session_id": session_id, "user_id": user_id}, order="created_at.asc"
        )

    async def append_events(self, events: list[SessionEventRecord]) -> None:
        await self._insert("session_events", events)

    async def list_events(self, session_id: str, user_id: str) -> list[SessionEventRecord]:
        return await self._select(
            "session_events", SessionEventRecord, {"session_id": session_id, "user_id": user_id}, order="occurred_at.asc"
        )

    async def ping(self) -> bool:
        try:
            await self._request("GET", "/learning_sessions", params={"select": "id", "limit": "1"})
            return True
        except UpstreamError:
            return False

    async def close(self) -> None:
        await self._client.aclose()
