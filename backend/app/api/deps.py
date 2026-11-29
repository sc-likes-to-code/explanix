"""FastAPI dependencies."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Header, Request

from app.core.container import Container
from app.core.security import CurrentUser, authenticate_token
from app.models.records import UserRecord


def get_container(request: Request) -> Container:
    return request.app.state.container


ContainerDep = Annotated[Container, Depends(get_container)]


async def get_current_user(
    container: ContainerDep,
    authorization: Annotated[str | None, Header()] = None,
) -> CurrentUser:
    token = None
    if authorization:
        scheme, _, value = authorization.partition(" ")
        if scheme.lower() == "bearer" and value:
            token = value.strip()
    user = authenticate_token(token, container.settings)
    # Ensure the public.users row exists (idempotent upsert).
    await container.repo.upsert_user(UserRecord(id=user.id, email=user.email, display_name=user.display_name))
    return user


UserDep = Annotated[CurrentUser, Depends(get_current_user)]
