"""Topic knowledge base, loaded from ``app/knowledge/topics/*.json`` at startup."""

from __future__ import annotations

import json
from pathlib import Path

from app.core.errors import NotFoundError
from app.schemas.topics import TopicDetail, TopicSummary

KNOWLEDGE_DIR = Path(__file__).resolve().parent.parent / "knowledge" / "topics"


class TopicService:
    def __init__(self, topics: list[TopicDetail]) -> None:
        self._topics = {t.id: t for t in topics}
        self._validate()

    @classmethod
    def from_directory(cls, directory: Path = KNOWLEDGE_DIR) -> TopicService:
        topics = []
        for path in sorted(directory.glob("*.json")):
            raw = json.loads(path.read_text(encoding="utf-8"))
            raw["concept_count"] = len(raw.get("concepts", []))
            topics.append(TopicDetail.model_validate(raw))
        return cls(topics)

    def _validate(self) -> None:
        """Fail fast on broken references in the knowledge base."""
        for topic in self._topics.values():
            concept_ids = {c.id for c in topic.concepts}
            for concept in topic.concepts:
                for rel in concept.relationships:
                    if rel.target_concept_id not in concept_ids:
                        raise ValueError(f"{topic.id}: {concept.id} relates to unknown concept {rel.target_concept_id}")
            for m in topic.misconceptions:
                if m.concept_id not in concept_ids:
                    raise ValueError(f"{topic.id}: misconception {m.id} references unknown concept {m.concept_id}")

    def list(self) -> list[TopicSummary]:
        return [TopicSummary.model_validate(t.model_dump(include=set(TopicSummary.model_fields))) for t in self._topics.values()]

    def get(self, topic_id: str) -> TopicDetail:
        topic = self._topics.get(topic_id)
        if topic is None:
            raise NotFoundError(f"Topic '{topic_id}' not found")
        return topic
