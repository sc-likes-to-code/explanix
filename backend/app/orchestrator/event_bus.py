"""In-process publish/subscribe for session events.

The orchestrator publishes; WebSocket connections subscribe per session.
Replace with Redis pub/sub (same interface) when running multiple instances.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Awaitable, Callable

from app.core.logging import get_logger
from app.schemas.events import SessionEvent

logger = get_logger(__name__)

Subscriber = Callable[[SessionEvent], Awaitable[None]]


class EventBus:
    def __init__(self) -> None:
        self._subscribers: dict[str, set[Subscriber]] = defaultdict(set)

    def subscribe(self, session_id: str, subscriber: Subscriber) -> Callable[[], None]:
        self._subscribers[session_id].add(subscriber)

        def unsubscribe() -> None:
            self._subscribers[session_id].discard(subscriber)
            if not self._subscribers[session_id]:
                self._subscribers.pop(session_id, None)

        return unsubscribe

    async def publish(self, events: list[SessionEvent]) -> None:
        for event in events:
            for subscriber in list(self._subscribers.get(event.session_id, ())):
                try:
                    await subscriber(event)
                except Exception:  # a broken socket must not break the session
                    logger.warning("subscriber_failed", extra={"session_id": event.session_id}, exc_info=True)

    def subscriber_count(self, session_id: str) -> int:
        return len(self._subscribers.get(session_id, ()))
