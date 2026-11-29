"""Authentication.

Supabase Auth issues JWT access tokens to the browser. The backend verifies
them on every request:

* If ``SUPABASE_JWT_SECRET`` is set, tokens are verified locally with HS256
  (legacy Supabase projects).
* Otherwise tokens are verified against the project's JWKS endpoint
  (``/auth/v1/.well-known/jwks.json``), which covers asymmetric signing keys.

In ``AUTH_MODE=development`` a request without a token is attributed to a
fixed development user. That mode is rejected at startup in production.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import jwt

from app.core.config import AuthMode, Settings
from app.core.errors import AuthenticationError
from app.core.logging import get_logger

logger = get_logger(__name__)


@dataclass(frozen=True, slots=True)
class CurrentUser:
    id: str
    email: str | None
    display_name: str | None
    is_development_user: bool = False


@lru_cache(maxsize=4)
def _jwks_client(jwks_url: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(jwks_url, cache_keys=True, lifespan=600)


def _decode(token: str, settings: Settings) -> dict:
    options = {"require": ["sub", "exp"]}
    try:
        if settings.supabase_jwt_secret:
            return jwt.decode(
                token, settings.supabase_jwt_secret, algorithms=["HS256"], audience="authenticated", options=options
            )
        if not settings.supabase_url:
            raise AuthenticationError("Token verification is not configured")
        signing_key = _jwks_client(f"{settings.supabase_url}/auth/v1/.well-known/jwks.json").get_signing_key_from_jwt(token)
        return jwt.decode(
            token,
            signing_key.key,
            algorithms=["ES256", "RS256"],
            audience="authenticated",
            issuer=f"{settings.supabase_url}/auth/v1",
            options=options,
        )
    except jwt.ExpiredSignatureError as exc:
        raise AuthenticationError("Access token has expired") from exc
    except jwt.PyJWTError as exc:
        logger.info("token_rejected", extra={"reason": type(exc).__name__})
        raise AuthenticationError("Invalid access token") from exc


def development_user(settings: Settings) -> CurrentUser:
    return CurrentUser(
        id=settings.dev_user_id,
        email=settings.dev_user_email,
        display_name=settings.dev_user_name,
        is_development_user=True,
    )


def authenticate_token(token: str | None, settings: Settings) -> CurrentUser:
    """Resolve the caller from a bearer token (or the dev user in dev mode)."""
    if not token:
        if settings.auth_mode == AuthMode.DEVELOPMENT:
            return development_user(settings)
        raise AuthenticationError("Missing access token")

    if settings.auth_mode == AuthMode.DEVELOPMENT and token == "development":
        return development_user(settings)

    claims = _decode(token, settings)
    metadata = claims.get("user_metadata") or {}
    return CurrentUser(
        id=str(claims["sub"]),
        email=claims.get("email"),
        display_name=metadata.get("full_name") or metadata.get("name"),
    )
