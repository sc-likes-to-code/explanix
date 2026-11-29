"""Text matching helpers shared by deterministic engines."""

from __future__ import annotations

import re


def normalize_text(text: str) -> str:
    text = text.lower().replace("’", "'").replace("₂", "2").replace("₆", "6").replace("₁₂", "12")
    text = re.sub(r"[^a-z0-9'\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def contains_phrase(normalized_text: str, phrase: str) -> bool:
    needle = normalize_text(phrase)
    if not needle:
        return False
    return re.search(rf"(?<![a-z0-9]){re.escape(needle)}(?![a-z0-9])", normalized_text) is not None


def count_matches(normalized_text: str, phrases: list[str]) -> list[str]:
    return [p for p in phrases if contains_phrase(normalized_text, p)]
