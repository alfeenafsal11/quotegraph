"""Validated lesson memory: candidate->active lifecycle, similarity merge, utility, pruning."""

from __future__ import annotations

import json
import math
from pathlib import Path

from quotegraph.core.schema import Lesson
from quotegraph.retrieval.embedder import EmbedderProtocol


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(y * y for y in b)) or 1.0
    return dot / (na * nb)


def lesson_utility(lesson: Lesson) -> float:
    """Laplace-smoothed utility u = (successes + 1) / (trials + 2)."""
    return (lesson.successes + 1) / (lesson.trials + 2)


def _lesson_text(lesson: Lesson) -> str:
    tags = " ".join(f"{k}={v}" for k, v in sorted(lesson.condition_tags.items()))
    return f"{tags} | {lesson.action.type}: {lesson.action.params} | {lesson.rationale}"


class LessonStore:
    """Lesson lifecycle, deduplication, utility tracking, and similarity*utility retrieval."""

    def __init__(
        self,
        embedder: EmbedderProtocol,
        store_path: Path | str | None = None,
        promotion_threshold: int = 2,
        merge_similarity: float = 0.90,
        prune_min_trials: int = 5,
        prune_min_utility: float = 0.30,
    ) -> None:
        self.embedder = embedder
        self.store_path = Path(store_path) if store_path else None
        self.promotion_threshold = promotion_threshold
        self.merge_similarity = merge_similarity
        self.prune_min_trials = prune_min_trials
        self.prune_min_utility = prune_min_utility
        self._lessons: dict[str, tuple[str, Lesson, list[float]]] = {}
        if self.store_path and self.store_path.exists():
            self._load()

    def _load(self) -> None:
        assert self.store_path is not None
        raw = json.loads(self.store_path.read_text(encoding="utf-8"))
        for item in raw:
            les = Lesson.model_validate(item["lesson"])
            self._lessons[les.id] = (item["domain"], les, item["embedding"])

    def _save(self) -> None:
        if self.store_path is None:
            return
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        payload = [
            {"domain": dom, "lesson": les.model_dump(mode="json"), "embedding": emb}
            for dom, les, emb in self._lessons.values()
        ]
        self.store_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def add_or_merge(self, domain: str, lesson: Lesson) -> Lesson:
        """Insert as candidate or merge into an existing lesson at sim >= 0.90 + same action."""
        emb = self.embedder.encode_documents([_lesson_text(lesson)])[0]

        best_id: str | None = None
        best_sim = -1.0
        for lid, (dom, existing, ex_emb) in self._lessons.items():
            if dom != domain or existing.status == "pruned":
                continue
            if existing.action.type != lesson.action.type:
                continue
            sim = _cosine(emb, ex_emb)
            if sim >= self.merge_similarity and sim > best_sim:
                best_sim = sim
                best_id = lid

        if best_id is not None:
            dom, existing, ex_emb = self._lessons[best_id]
            existing.evidence_count += 1
            if existing.evidence_count >= self.promotion_threshold and existing.status == "candidate":
                existing.status = "active"
            self._lessons[best_id] = (dom, existing, ex_emb)
            self._save()
            return existing

        lesson.status = (
            "active"
            if lesson.evidence_count >= self.promotion_threshold
            else "candidate"
        )
        self._lessons[lesson.id] = (domain, lesson, emb)
        self._save()
        return lesson

    def record_outcome(self, lesson_id: str, success: bool) -> Lesson | None:
        """Update trials/successes and prune if trials >= 5 and utility < 0.30."""
        if lesson_id not in self._lessons:
            return None
        dom, les, emb = self._lessons[lesson_id]
        les.trials += 1
        if success:
            les.successes += 1
        if les.trials >= self.prune_min_trials and lesson_utility(les) < self.prune_min_utility:
            les.status = "pruned"
        self._lessons[lesson_id] = (dom, les, emb)
        self._save()
        return les

    def retrieve(self, domain: str, query_text: str, top_k: int = 3) -> list[Lesson]:
        """Retrieve top-k active lessons for domain ranked by similarity * utility."""
        active = [
            (les, emb)
            for dom, les, emb in self._lessons.values()
            if dom == domain and les.status == "active"
        ]
        if not active:
            return []
        q_emb = self.embedder.encode_queries([query_text])[0]
        scored = []
        for les, emb in active:
            sim = max(0.0, _cosine(q_emb, emb))
            score = sim * lesson_utility(les)
            scored.append((score, les.id, les))
        scored.sort(key=lambda t: (-t[0], t[1]))
        return [t[2] for t in scored[:top_k]]

    def list_lessons(self, domain: str, status: str | None = None) -> list[Lesson]:
        return [
            les
            for dom, les, _ in self._lessons.values()
            if dom == domain and (status is None or les.status == status)
        ]
