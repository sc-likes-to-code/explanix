"""WebSocket channel: ``/ws/learning/{session_id}``.

Protocol (see docs/api.md#websocket):

1. Client connects and, within 5 s, sends ``{"type": "AUTH", "token": "<supabase access token>"}``.
   (Tokens are not accepted in the URL, which would leak them into logs.)
   In development auth mode the token may be omitted.
2. Server verifies the token and session ownership, then streams every
   ``SessionEvent`` for that session as JSON.
3. Client may send SPEECH_STARTED / SPEECH_ENDED (learner voice activity),
   ASSISTANT_SPEECH_STARTED / ASSISTANT_SPEECH_ENDED (Explanix's TTS output),
   TRANSCRIPT / CONSENT / PING.
4. While connected, the server ticks the CAIE timers once per second.
5. On disconnect, open speech is closed and any thinking-time hold released.

Close codes: 4401 unauthenticated, 4404 session not found, 4400 bad message.
"""

from __future__ import annotations

import asyncio
import contextlib

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from app.core.errors import AppError, AuthenticationError, NotFoundError
from app.core.logging import get_logger
from app.core.security import authenticate_token
from app.models.records import UserRecord
from app.schemas.enums import ConsentSource
from app.schemas.events import ClientMessage, ClientMessageType, SessionEvent, SessionEventType, make_event
from app.schemas.learning import ConsentSubmission, SpeechSubmission

logger = get_logger(__name__)
router = APIRouter()

AUTH_TIMEOUT_SECONDS = 5.0
TICK_SECONDS = 1.0


@router.websocket("/ws/learning/{session_id}")
async def learning_socket(websocket: WebSocket, session_id: str) -> None:
    container = websocket.app.state.container
    orchestrator = container.orchestrator
    await websocket.accept()

    try:
        first = await asyncio.wait_for(websocket.receive_json(), timeout=AUTH_TIMEOUT_SECONDS)
        auth = ClientMessage.model_validate(first)
        if auth.type != ClientMessageType.AUTH:
            raise AuthenticationError("First message must be AUTH")
        user = authenticate_token(auth.token, container.settings)
        await container.repo.upsert_user(UserRecord(id=user.id, email=user.email, display_name=user.display_name))
        await orchestrator.runtime_for(user, session_id)
    except (TimeoutError, AuthenticationError, ValidationError, ValueError):
        await websocket.close(code=4401, reason="Unauthenticated")
        return
    except NotFoundError:
        await websocket.close(code=4404, reason="Session not found")
        return
    except WebSocketDisconnect:
        return

    send_lock = asyncio.Lock()

    async def send(event: SessionEvent) -> None:
        async with send_lock:
            await websocket.send_text(event.model_dump_json())

    unsubscribe = container.bus.subscribe(session_id, send)
    await websocket.send_json({"type": "READY", "session_id": session_id})

    async def ticker() -> None:
        while True:
            await asyncio.sleep(TICK_SECONDS)
            try:
                await orchestrator.tick(session_id)
            except Exception:
                logger.warning("tick_failed", extra={"session_id": session_id}, exc_info=True)

    tick_task = asyncio.create_task(ticker())
    try:
        while True:
            raw = await websocket.receive_json()
            try:
                message = ClientMessage.model_validate(raw)
                if message.type == ClientMessageType.PING:
                    async with send_lock:
                        await websocket.send_json({"type": "PONG"})
                elif message.type in (ClientMessageType.SPEECH_STARTED, ClientMessageType.SPEECH_ENDED):
                    await orchestrator.speech_activity(user, session_id, message.type == ClientMessageType.SPEECH_STARTED)
                elif message.type in (ClientMessageType.ASSISTANT_SPEECH_STARTED, ClientMessageType.ASSISTANT_SPEECH_ENDED):
                    await orchestrator.assistant_speech(
                        user, session_id, message.type == ClientMessageType.ASSISTANT_SPEECH_STARTED
                    )
                elif message.type == ClientMessageType.TRANSCRIPT:
                    container.speech_limiter.check(user.id)
                    await orchestrator.submit_speech(
                        user,
                        session_id,
                        SpeechSubmission(
                            text=message.text or "",
                            is_final=message.is_final,
                            confidence=message.confidence,
                            language=message.language or "en-US",
                        ),
                    )
                elif message.type == ClientMessageType.CONSENT:
                    await orchestrator.submit_consent(
                        user,
                        session_id,
                        ConsentSubmission(
                            decision=message.decision,
                            utterance=message.utterance,
                            source=ConsentSource.VOICE if message.utterance else ConsentSource.BUTTON,
                        ),
                    )
            except (ValidationError, AppError) as exc:
                code = exc.code if isinstance(exc, AppError) else "validation_error"
                text = exc.message if isinstance(exc, AppError) else "Invalid message"
                await send(make_event(session_id, SessionEventType.ERROR, {"code": code, "message": text}))
    except WebSocketDisconnect:
        pass
    finally:
        tick_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await tick_task
        unsubscribe()
        # Speech state reported by this connection is no longer trustworthy:
        # close the open speaking segment and release any timer hold.
        try:
            await orchestrator.client_disconnected(session_id)
        except Exception:
            logger.warning("disconnect_cleanup_failed", extra={"session_id": session_id}, exc_info=True)
