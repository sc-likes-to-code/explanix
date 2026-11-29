from app.core.config import DatabaseBackend, Settings
from app.database.memory_repository import InMemoryRepository
from app.database.repository import Repository
from app.database.supabase_repository import SupabaseRepository


def build_repository(settings: Settings) -> Repository:
    if settings.database_backend == DatabaseBackend.SUPABASE:
        assert settings.supabase_url and settings.supabase_service_role_key
        return SupabaseRepository(settings.supabase_url, settings.supabase_service_role_key)
    return InMemoryRepository()


__all__ = ["InMemoryRepository", "Repository", "SupabaseRepository", "build_repository"]
