from __future__ import annotations

from app.core.security import CurrentUser
from app.database.repository import Repository
from app.models.records import PreferencesRecord
from app.schemas.preferences import UserPreferences


class PreferenceService:
    def __init__(self, repo: Repository) -> None:
        self.repo = repo

    async def get(self, user: CurrentUser) -> UserPreferences:
        record = await self.repo.get_preferences(user.id)
        if record is None:
            return UserPreferences()
        return UserPreferences.model_validate(record.model_dump(exclude={"user_id", "updated_at"}))

    async def put(self, user: CurrentUser, prefs: UserPreferences) -> UserPreferences:
        data = prefs.model_dump(mode="json", exclude={"max_wait_seconds"})
        await self.repo.put_preferences(PreferencesRecord(user_id=user.id, **data))
        return prefs
