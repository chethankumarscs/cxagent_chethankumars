"""Hybrid retrieval: dense plus lexical, fused, filtered, reranked, freshness aware.

Design notes that matter in a CX context:
  * Lexical retrieval is not optional. Account names, error codes, ticket ids, SKU
    names and contract clause numbers are exactly the terms dense retrieval blurs.
  * Reciprocal rank fusion avoids having to calibrate two incomparable score scales.
  * Authority and recency are first class. A signed MSA outranks a Slack message,
    and this quarter's usage outranks last year's, even on a weaker text match.
  * Everything returned carries provenance so the answer can cite it.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..util.clock import days_between, iso
from ..util.log import get_logger
from .store import ScoredChunk, VectorStore

log = get_logger("rag.retrieve")

RRF_K = 60


@dataclass
class RetrievalResult:
    chunks: list[ScoredChunk] = field(default_factory=list)
    query: str = ""
    filters: dict[str, Any] = field(default_factory=dict)
    total_candidates: int = 0
    retrieved_at: str = field(default_factory=iso)
    notes: list[str] = field(default_factory=list)

    @property
    def is_empty(self) -> bool:
        return not self.chunks

    def as_context(self, max_chars: int = 8000) -> str:
        """Render retrieved evidence with stable reference ids for citation."""
        parts: list[str] = []
        used = 0
        for i, c in enumerate(self.chunks, start=1):
            head = " > ".join(c.heading_path) if c.heading_path else c.source
            block = f"[E{i}] source={c.source} | {head} | as_of={c.metadata.get('effective_date') or c.retrieved_at}\n{c.text}"
            if used + len(block) > max_chars:
                self.notes.append(f"context truncated after {i-1} of {len(self.chunks)} chunks")
                break
            parts.append(block)
            used += len(block)
        return "\n\n".join(parts)

    def reference_map(self) -> dict[str, dict[str, Any]]:
        return {
            f"E{i}": {
                "chunk_id": c.chunk_id,
                "document_id": c.document_id,
                "source": c.source,
                "as_of": c.metadata.get("effective_date") or c.retrieved_at,
                "authority": c.metadata.get("authority", 3),
            }
            for i, c in enumerate(self.chunks, start=1)
        }


class Retriever:
    def __init__(self, store: VectorStore, embedder, reranker=None, freshness_half_life_days: int = 180):
        self.store = store
        self.embedder = embedder
        self.reranker = reranker
        self.half_life = freshness_half_life_days

    def retrieve(
        self,
        query: str,
        *,
        tenant_id: str,
        account_id: str | None = None,
        filters: dict[str, Any] | None = None,
        k: int = 8,
        candidate_k: int = 30,
        use_rerank: bool = True,
    ) -> RetrievalResult:
        f = dict(filters or {})
        if account_id:
            f["account_id"] = account_id

        dense: list[ScoredChunk] = []
        try:
            qvec = self.embedder.embed_one(query)
            dense = self.store.dense_search(qvec, tenant_id=tenant_id, filters=f, k=candidate_k)
        except Exception as e:  # noqa: BLE001
            log.warning("dense retrieval unavailable (%s), using lexical only", str(e)[:120])

        lexical = self.store.keyword_search(query, tenant_id=tenant_id, filters=f, k=candidate_k)
        fused = _rrf_fuse([dense, lexical])
        total = len({c.chunk_id for c in dense} | {c.chunk_id for c in lexical})

        for c in fused:
            c.score = round(c.score * self._priority_multiplier(c), 6)
        fused.sort(key=lambda c: c.score, reverse=True)

        top = fused[: max(k * 3, k)]
        if use_rerank and self.reranker and top:
            top = self.reranker.rerank(query, top, k=k)
        else:
            top = top[:k]

        result = RetrievalResult(chunks=top, query=query, filters=f, total_candidates=total)
        if not top:
            result.notes.append("no evidence retrieved for this query")
        return result

    def _priority_multiplier(self, chunk: ScoredChunk) -> float:
        """Combine source authority and recency into a single multiplier.

        authority: 1 low (chat message) to 5 high (signed contract, system of record)
        recency: exponential decay with a configurable half life
        """
        authority = float(chunk.metadata.get("authority", 3))
        auth_factor = 0.75 + (authority / 10.0)        # 0.85 to 1.25

        as_of = chunk.metadata.get("effective_date") or chunk.retrieved_at
        try:
            age_days = max(0, days_between(as_of))
        except Exception:  # noqa: BLE001
            age_days = 0
        decay = 0.5 ** (age_days / self.half_life) if self.half_life else 1.0
        recency_factor = 0.7 + 0.3 * decay             # never below 0.7, old does not mean worthless

        if chunk.metadata.get("doc_type") in ("contract", "msa", "sow", "policy"):
            recency_factor = max(recency_factor, 0.95)  # contracts stay authoritative

        return auth_factor * recency_factor


def _rrf_fuse(rankings: list[list[ScoredChunk]]) -> list[ScoredChunk]:
    """Reciprocal rank fusion. Combines rankings without needing comparable scores."""
    scores: dict[str, float] = {}
    by_id: dict[str, ScoredChunk] = {}
    for ranking in rankings:
        for rank, chunk in enumerate(ranking, start=1):
            scores[chunk.chunk_id] = scores.get(chunk.chunk_id, 0.0) + 1.0 / (RRF_K + rank)
            if chunk.chunk_id not in by_id:
                by_id[chunk.chunk_id] = chunk
            else:
                by_id[chunk.chunk_id].method = "hybrid"
    out = []
    for cid, score in sorted(scores.items(), key=lambda x: x[1], reverse=True):
        c = by_id[cid]
        c.score = round(score, 6)
        out.append(c)
    return out
