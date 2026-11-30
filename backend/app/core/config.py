"""Application configuration.

All configuration is read from environment variables (or a local `.env` file)
and validated once at startup. Nothing else in the codebase should read
`os.environ` directly.
"""

from __future__ import annotations

from enum import Enum
from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Environment(str, Enum):
    DEVELOPMENT = "development"
    TEST = "test"
    PRODUCTION = "production"


class AuthMode(str, Enum):
    """How API callers are authenticated.

    - ``supabase``: a Supabase Auth access token (JWT) is required.
    - ``development``: requests without a token are attributed to a fixed
      development user. Never allowed in production.
    """

    SUPABASE = "supabase"
    DEVELOPMENT = "development"


class DatabaseBackend(str, Enum):
    MEMORY = "memory"
    SUPABASE = "supabase"


class AIProvider(str, Enum):
    GEMINI = "gemini"
    MOCK = "mock"


class VoiceProviderMode(str, Enum):
    AUTO = "auto"
    ELEVENLABS = "elevenlabs"
    BROWSER = "browser"
    MOCK = "mock"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(_BACKEND_ENV_FILE, ".env"), env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Explanix API"
    environment: Environment = Environment.DEVELOPMENT
    log_level: str = "INFO"
    log_json: bool = False

    # Comma-separated list of allowed origins for CORS.
    cors_origins: str = "http://localhost:3000"

    # --- Auth -----------------------------------------------------------
    auth_mode: AuthMode = AuthMode.DEVELOPMENT
    dev_user_id: str = "00000000-0000-4000-8000-000000000001"
    dev_user_email: str = "dev@explanix.local"
    dev_user_name: str = "Dev Learner"
    # Optional: legacy HS256 JWT secret. When absent, tokens are verified
    # against the project's JWKS endpoint (asymmetric signing keys).
    supabase_jwt_secret: str | None = None

    # --- Supabase ---------------------------------------------------------
    supabase_url: str | None = None
    supabase_service_role_key: str | None = None
    database_url: str | None = None
    database_backend: DatabaseBackend | None = None  # auto-detected when unset

    # --- AI -----------------------------------------------------------------
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_timeout_seconds: float = Field(default=20.0, gt=0, le=120)
    gemini_max_retries: int = Field(default=1, ge=0, le=3)
    ai_provider: AIProvider | None = None  # auto-detected when unset

    # --- Voice providers (ElevenLabs primary + browser fallback) ------------
    voice_tts_provider: VoiceProviderMode = VoiceProviderMode.AUTO
    voice_stt_provider: VoiceProviderMode = VoiceProviderMode.AUTO
    elevenlabs_api_key: str | None = None
    elevenlabs_base_url: str = "https://api.elevenlabs.io"
    elevenlabs_tts_model: str = "eleven_flash_v2_5"
    elevenlabs_tts_multilingual_model: str = "eleven_multilingual_v2"
    elevenlabs_stt_model: str = "scribe_v2_realtime"
    elevenlabs_voice_id: str = "JBFqnCBsd6RMkjVDRZzb"
    elevenlabs_voice_id_hi: str | None = None
    elevenlabs_voice_id_bn: str | None = None
    elevenlabs_timeout_seconds: float = Field(default=15.0, gt=0, le=60)
    elevenlabs_max_retries: int = Field(default=1, ge=0, le=3)
    # Legacy/reserved aliases (still honored as fallback when ELEVENLABS_API_KEY is unset)
    stt_api_key: str | None = None
    tts_api_key: str | None = None

    # --- Rate limiting --------------------------------------------------------
    rate_limit_speech_per_minute: int = Field(default=60, ge=1)
    rate_limit_voice_per_minute: int = Field(default=60, ge=1)

    @field_validator(
        "database_backend",
        "ai_provider",
        "supabase_url",
        "supabase_service_role_key",
        "supabase_jwt_secret",
        "database_url",
        "gemini_api_key",
        "elevenlabs_api_key",
        "elevenlabs_voice_id_hi",
        "elevenlabs_voice_id_bn",
        "stt_api_key",
        "tts_api_key",
        mode="before",
    )
    @classmethod
    def _empty_str_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("supabase_url", "elevenlabs_base_url")
    @classmethod
    def _strip_url(cls, value: str | None) -> str | None:
        return value.rstrip("/") if value else value

    @model_validator(mode="after")
    def _resolve_and_validate(self) -> Settings:
        if self.database_backend is None:
            self.database_backend = DatabaseBackend.SUPABASE if self.supabase_configured else DatabaseBackend.MEMORY
        if self.ai_provider is None:
            self.ai_provider = AIProvider.GEMINI if self.gemini_api_key else AIProvider.MOCK

        if self.database_backend == DatabaseBackend.SUPABASE and not self.supabase_configured:
            raise ValueError("DATABASE_BACKEND=supabase requires SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY")
        if self.ai_provider == AIProvider.GEMINI and not self.gemini_api_key:
            raise ValueError("AI_PROVIDER=gemini requires GEMINI_API_KEY")
        if self.voice_tts_provider == VoiceProviderMode.ELEVENLABS and not self.effective_tts_api_key:
            raise ValueError("VOICE_TTS_PROVIDER=elevenlabs requires ELEVENLABS_API_KEY (or TTS_API_KEY)")
        if self.voice_stt_provider == VoiceProviderMode.ELEVENLABS and not self.effective_stt_api_key:
            raise ValueError("VOICE_STT_PROVIDER=elevenlabs requires ELEVENLABS_API_KEY (or STT_API_KEY)")

        if self.environment == Environment.PRODUCTION:
            if self.auth_mode == AuthMode.DEVELOPMENT:
                raise ValueError("AUTH_MODE=development is not allowed in production")
            if self.database_backend == DatabaseBackend.MEMORY:
                raise ValueError("The in-memory database is not allowed in production")
            if "*" in self.cors_origin_list:
                raise ValueError("Wildcard CORS origins are not allowed in production")
        if self.auth_mode == AuthMode.SUPABASE and not self.supabase_url:
            raise ValueError("AUTH_MODE=supabase requires SUPABASE_URL")
        return self

    @property
    def supabase_configured(self) -> bool:
        return bool(self.supabase_url and self.supabase_service_role_key)

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def effective_tts_api_key(self) -> str | None:
        return self.elevenlabs_api_key or self.tts_api_key

    @property
    def effective_stt_api_key(self) -> str | None:
        return self.elevenlabs_api_key or self.stt_api_key

    @property
    def is_production(self) -> bool:
        return self.environment == Environment.PRODUCTION


@lru_cache
def get_settings() -> Settings:
    return Settings()
