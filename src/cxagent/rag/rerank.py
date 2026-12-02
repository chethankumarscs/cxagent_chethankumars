"""Reranking. A cheap model, or a heuristic, re-scores candidates for relevance.

Retrieval optimises for recall, reranking optimises for precision. Running a small
fast model over thirty candidates costs a fraction of a cent and materially improves
answer quality, which is why the router has a dedicated `rerank` task class.
"""
from __future__ import annotations

import json
import re

from ..util.log import get_logger
from .store import ScoredChunk

log = get_logger("rag.rerank")

PROMPT = """Score how well each passage helps answer the question.
Return ONLY a JSON object mapping passage number to a score from 0 to 10. No prose.

Question: {query}

Passages:
{passages}
"""


class LLMReranker:
    def __init__(self, router, task: str = "rerank"):
        self.router = router
        self.task = task

    def rerank(self, query: str, chunks: list[ScoredChunk], k: int = 8) -> list[ScoredChunk]:
        if len(chunks) <= k:
            return chunks
        from ..models.base import Message

        passages = "\n\n".join(f"[{i}] {c.text[:600]}" for i, c in enumerate(chunks))
        try:
            resp = self.router.complete(
                [Message("user", PROMPT.format(query=query, passages=passages))],
                task=self.task,
                temperature=0.0,
            )
            scores = _parse_scores(resp.text, len(chunks))
        except Exception as e:  # noqa: BLE001
            log.warning("LLM rerank failed (%s), using heuristic", str(e)[:120])
            return HeuristicReranker().rerank(query, chunks, k=k)

        if not scores:
            return HeuristicReranker().rerank(query, chunks, k=k)

        ranked = sorted(enumerate(chunks), key=lambda pair: scores.get(pair[0], 0.0), reverse=True)
        out = []
        for idx, chunk in ranked[:k]:
            chunk.score = round(scores.get(idx, 0.0) / 10.0, 4)
            out.append(chunk)
        return out


class HeuristicReranker:
    """Deterministic fallback: term overlap, heading match, position, length sanity."""

    def rerank(self, query: str, chunks: list[ScoredChunk], k: int = 8) -> list[ScoredChunk]:
        terms = set(re.findall(r"[a-z0-9]{3,}", query.lower()))
        scored: list[tuple[float, ScoredChunk]] = []
        for c in chunks:
            text_terms = set(re.findall(r"[a-z0-9]{3,}", c.text.lower()))
            overlap = len(terms & text_terms) / (len(terms) or 1)
            heading = " ".join(c.heading_path).lower()
            heading_bonus = 0.25 if any(t in heading for t in terms) else 0.0
            length_penalty = 0.1 if len(c.text) < 120 else 0.0
            scored.append((c.score + overlap + heading_bonus - length_penalty, c))
        scored.sort(key=lambda x: x[0], reverse=True)
        out = []
        for s, c in scored[:k]:
            c.score = round(s, 4)
            out.append(c)
        return out


def _parse_scores(text: str, n: int) -> dict[int, float]:
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if not m:
        return {}
    try:
        raw = json.loads(m.group(0))
    except json.JSONDecodeError:
        return {}
    out: dict[int, float] = {}
    for key, value in raw.items():
        try:
            idx = int(re.sub(r"\D", "", str(key)))
            if 0 <= idx < n:
                out[idx] = float(value)
        except (ValueError, TypeError):
            continue
    return out
