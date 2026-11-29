"""In-memory repository for local development and tests. Data is lost on restart."""

from __future__ import annotations

import asyncio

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


class InMemoryRepository:
    name = "memory"

    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self.users: dict[str, UserRecord] = {}
        self.preferences: dict[str, PreferencesRecord] = {}
        self.sessions: dict[str, SessionRecord] = {}
        self.session_concepts: dict[tuple[str, str], SessionConceptRecord] = {}
        self.recall_episodes: dict[str, RecallEpisodeRecord] = {}
        self.intervention_events: list[InterventionEventRecord] = []
        self.misconceptions: dict[tuple[str, str], MisconceptionRecord] = {}
        self.mastery: dict[tuple[str, str, str], MasteryRecord] = {}
        self.messages: list[MessageRecord] = []
        self.events: list[SessionEventRecord] = []

    async def upsert_user(self, user: UserRecord) -> UserRecord:
        async with self._lock:
            existing = self.users.get(user.id)
            if existing:
                user = existing.model_copy(
                    update={
                        "email": user.email or existing.email,
                        "display_name": user.display_name or existing.display_name,
                        "updated_at": user.updated_at,
                    }
                )
            self.users[user.id] = user
            return user

    async def get_preferences(self, user_id: str) -> PreferencesRecord | None:
        return self.preferences.get(user_id)

    async def put_preferences(self, prefs: PreferencesRecord) -> PreferencesRecord:
        self.preferences[prefs.user_id] = prefs
        return prefs

    async def create_session(self, session: SessionRecord) -> SessionRecord:
        self.sessions[session.id] = session
        return session

    async def get_session(self, session_id: str, user_id: str) -> SessionRecord | None:
        session = self.sessions.get(session_id)
        return session if session and session.user_id == user_id else None

    async def update_session(self, session: SessionRecord) -> SessionRecord:
        self.sessions[session.id] = session
        return session

    async def list_sessions(self, user_id: str, limit: int = 20) -> list[SessionRecord]:
        items = [s for s in self.sessions.values() if s.user_id == user_id]
        return sorted(items, key=lambda s: s.started_at, reverse=True)[:limit]

    async def upsert_session_concepts(self, concepts: list[SessionConceptRecord]) -> None:
        for c in concepts:
            self.session_concepts[(c.session_id, c.concept_id)] = c

    async def list_session_concepts(self, session_id: str, user_id: str) -> list[SessionConceptRecord]:
        return [c for (sid, _), c in self.session_concepts.items() if sid == session_id and c.user_id == user_id]

    async def upsert_recall_episode(self, episode: RecallEpisodeRecord) -> None:
        self.recall_episodes[episode.id] = episode

    async def add_intervention_event(self, event: InterventionEventRecord) -> None:
        self.intervention_events.append(event)

    async def list_intervention_events(self, session_id: str, user_id: str) -> list[InterventionEventRecord]:
        return [e for e in self.intervention_events if e.session_id == session_id and e.user_id == user_id]

    async def upsert_misconception(self, item: MisconceptionRecord) -> None:
        self.misconceptions[(item.session_id, item.misconception_key)] = item

    async def list_misconceptions(self, session_id: str, user_id: str) -> list[MisconceptionRecord]:
        return [m for m in self.misconceptions.values() if m.session_id == session_id and m.user_id == user_id]

    async def upsert_mastery(self, item: MasteryRecord) -> None:
        key = (item.user_id, item.topic_id, item.concept_id)
        existing = self.mastery.get(key)
        if existing:
            item = item.model_copy(update={"id": existing.id, "sessions_count": existing.sessions_count + 1})
        self.mastery[key] = item

    async def list_mastery(self, user_id: str) -> list[MasteryRecord]:
        return [m for m in self.mastery.values() if m.user_id == user_id]

    async def add_message(self, message: MessageRecord) -> None:
        self.messages.append(message)

    async def list_messages(self, session_id: str, user_id: str) -> list[MessageRecord]:
        return [m for m in self.messages if m.session_id == session_id and m.user_id == user_id]

    async def append_events(self, events: list[SessionEventRecord]) -> None:
        self.events.extend(events)

    async def list_events(self, session_id: str, user_id: str) -> list[SessionEventRecord]:
        return [e for e in self.events if e.session_id == session_id and e.user_id == user_id]

    async def ping(self) -> bool:
        return True

    async def close(self) -> None:
        return None
