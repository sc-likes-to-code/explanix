"""Conversation context manager.

Keeps a bounded, ordered window of the conversation for prompting, so prompt
size stays predictable regardless of session length.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from app.schemas.enums import MessageRole


@dataclass(frozen=True, slots=True)
class ContextMessage:
    role: MessageRole
    text: str


class ConversationContext:
    def __init__(self, max_messages: int = 40, max_chars: int = 6000) -> None:
        self._messages: deque[ContextMessage] = deque(maxlen=max_messages)
        self.max_chars = max_chars

    def add(self, role: MessageRole, text: str) -> None:
        if text.strip():
            self._messages.append(ContextMessage(role, text.strip()))

    def student_text(self) -> str:
        return " ".join(m.text for m in self._messages if m.role == MessageRole.STUDENT)

    def latest_student_text(self) -> str:
        return next((m.text for m in reversed(self._messages) if m.role == MessageRole.STUDENT), "")

    def render(self) -> str:
        lines: list[str] = []
        total = 0
        for message in reversed(self._messages):
            line = f"{message.role.value.upper()}: {message.text}"
            if total + len(line) > self.max_chars:
                break
            lines.append(line)
            total += len(line)
        return "\n".join(reversed(lines)) or "(no speech yet)"

    def __len__(self) -> int:
        return len(self._messages)
