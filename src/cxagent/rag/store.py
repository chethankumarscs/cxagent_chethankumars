"""Vector and keyword store over SQLite, with tenant and account isolation.

Hybrid retrieval needs both a dense index and a lexical index. SQLite FTS5 provides
BM25 style lexical scoring out of the box, and dense scoring is exact cosine in
Python, which is fast enough into the low hundreds of thousands of chunks on a
laptop. For production scale, swap this class for pgvector or a managed vector DB:
the interface is deliberately small (upsert, dense_search, keyword_search, delete).
"""
from __future__ import annotations

import json
import math
import sqlite3
from dataclasses import dataclass
from typing import Any

from ..util.clock import iso
from ..util.log import get_logger
from .chunking import Chunk

log = get_logger("rag.store")


@dataclass
class ScoredChunk:
    chunk_id: str
    document_id: str
    text: str
    score: float
    metadata: dict[str, Any]
    heading_path: list[str]
    source: str
    retrieved_at: str
    method: str = "dense"


class VectorStore:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn
        self._init()

    def _init(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS chunks (
                id TEXT PRIMARY KEY,
                tenant_id TEXT NOT NULL,
                account_id TEXT,
                document_id TEXT NOT NULL,
                text TEXT NOT NULL,
                heading_path TEXT NOT NULL DEFAULT '[]',
                vector TEXT,
                metadata TEXT NOT NULL DEFAULT '{}',
                source TEXT NOT NULL DEFAULT 'unknown',
                doc_type TEXT,
                authority INTEGER NOT NULL DEFAULT 3,
                effective_date TEXT,
                ingested_at TEXT NOT NULL,
                ordinal INTEGER NOT NULL DEFAULT 0
            );
            CREATE INDEX IF NOT EXISTS idx_chunks_tenant ON chunks(tenant_id, account_id);
            CREATE INDEX IF NOT EXISTS idx_chunks_doc ON chunks(document_id);
            CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
                id UNINDEXED, tenant_id UNINDEXED, text, tokenize='porter unicode61'
            );
            """
        )
        self.conn.commit()

    # ------------------------------------------------------------------ write
    def upsert(self, chunks: list[Chunk], vectors: list[list[float]], *, tenant_id: str) -> int:
        if len(chunks) != len(vectors):
            raise ValueError("chunks and vectors must be the same length")
        now = iso()
        for chunk, vec in zip(chunks, vectors, strict=True):
            meta = chunk.metadata
            self.conn.execute(
                "INSERT OR REPLACE INTO chunks (id,tenant_id,account_id,document_id,text,heading_path,"
                "vector,metadata,source,doc_type,authority,effective_date,ingested_at,ordinal) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    chunk.id, tenant_id, meta.get("account_id"), chunk.document_id, chunk.text,
                    json.dumps(chunk.heading_path), json.dumps(vec), json.dumps(meta, default=str),
                    meta.get("source", chunk.document_id), meta.get("doc_type"),
                    int(meta.get("authority", 3)), meta.get("effective_date"), now, chunk.ordinal,
                ),
            )
            self.conn.execute("DELETE FROM chunks_fts WHERE id=?", (chunk.id,))
            self.conn.execute(
                "INSERT INTO chunks_fts (id, tenant_id, text) VALUES (?,?,?)",
                (chunk.id, tenant_id, chunk.contextual_text),
            )
        self.conn.commit()
        return len(chunks)

    def delete_document(self, document_id: str, tenant_id: str) -> int:
        ids = [r["id"] for r in self.conn.execute(
            "SELECT id FROM chunks WHERE document_id=? AND tenant_id=?", (document_id, tenant_id)
        ).fetchall()]
        for cid in ids:
            self.conn.execute("DELETE FROM chunks_fts WHERE id=?", (cid,))
        self.conn.execute("DELETE FROM chunks WHERE document_id=? AND tenant_id=?", (document_id, tenant_id))
        self.conn.commit()
        return len(ids)

    def delete_account(self, account_id: str, tenant_id: str) -> int:
        """Right to erasure at account granularity."""
        ids = [r["id"] for r in self.conn.execute(
            "SELECT id FROM chunks WHERE account_id=? AND tenant_id=?", (account_id, tenant_id)
        ).fetchall()]
        for cid in ids:
            self.conn.execute("DELETE FROM chunks_fts WHERE id=?", (cid,))
        self.conn.execute("DELETE FROM chunks WHERE account_id=? AND tenant_id=?", (account_id, tenant_id))
        self.conn.commit()
        log.info("erased %d chunks for account %s", len(ids), account_id)
        return len(ids)

    # ------------------------------------------------------------------ read
    def dense_search(
        self, query_vector: list[float], *, tenant_id: str, filters: dict[str, Any] | None = None, k: int = 20
    ) -> list[ScoredChunk]:
        rows = self._candidate_rows(tenant_id, filters)
        scored: list[tuple[float, sqlite3.Row]] = []
        for row in rows:
            if not row["vector"]:
                continue
            sim = _cosine(query_vector, json.loads(row["vector"]))
            if sim > 0:
                scored.append((sim, row))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [_to_scored(r, s, "dense") for s, r in scored[:k]]

    def keyword_search(
        self, query: str, *, tenant_id: str, filters: dict[str, Any] | None = None, k: int = 20
    ) -> list[ScoredChunk]:
        safe = _fts_escape(query)
        if not safe:
            return []
        try:
            rows = self.conn.execute(
                "SELECT c.*, bm25(chunks_fts) AS rank FROM chunks_fts "
                "JOIN chunks c ON c.id = chunks_fts.id "
                "WHERE chunks_fts MATCH ? AND chunks_fts.tenant_id = ? "
                "ORDER BY rank LIMIT ?",
                (safe, tenant_id, k * 3),
            ).fetchall()
        except sqlite3.OperationalError as e:
            log.warning("FTS query failed (%s), falling back to LIKE", e)
            rows = self.conn.execute(
                "SELECT *, 0 AS rank FROM chunks WHERE tenant_id=? AND text LIKE ? LIMIT ?",
                (tenant_id, f"%{query[:60]}%", k),
            ).fetchall()

        out: list[ScoredChunk] = []
        for row in rows:
            if not _matches_filters(row, filters):
                continue
            # bm25 returns lower is better and is negative, map to a positive score
            score = 1.0 / (1.0 + abs(row["rank"] or 0.0))
            out.append(_to_scored(row, score, "keyword"))
            if len(out) >= k:
                break
        return out

    def _candidate_rows(self, tenant_id: str, filters: dict[str, Any] | None) -> list[sqlite3.Row]:
        sql = "SELECT * FROM chunks WHERE tenant_id = ?"
        params: list[Any] = [tenant_id]
        f = filters or {}
        if f.get("account_id"):
            sql += " AND (account_id = ? OR account_id IS NULL)"
            params.append(f["account_id"])
        if f.get("doc_type"):
            types = f["doc_type"] if isinstance(f["doc_type"], list) else [f["doc_type"]]
            sql += f" AND doc_type IN ({','.join('?' * len(types))})"
            params.extend(types)
        if f.get("min_authority"):
            sql += " AND authority >= ?"
            params.append(int(f["min_authority"]))
        if f.get("effective_after"):
            sql += " AND (effective_date IS NULL OR effective_date >= ?)"
            params.append(f["effective_after"])
        return self.conn.execute(sql, params).fetchall()

    def stats(self, tenant_id: str) -> dict[str, Any]:
        row = self.conn.execute(
            "SELECT COUNT(*) n, COUNT(DISTINCT document_id) d, COUNT(DISTINCT account_id) a "
            "FROM chunks WHERE tenant_id=?",
            (tenant_id,),
        ).fetchone()
        return {"chunks": row["n"], "documents": row["d"], "accounts": row["a"]}


def _to_scored(row: sqlite3.Row, score: float, method: str) -> ScoredChunk:
    return ScoredChunk(
        chunk_id=row["id"],
        document_id=row["document_id"],
        text=row["text"],
        score=round(score, 6),
        metadata=json.loads(row["metadata"]),
        heading_path=json.loads(row["heading_path"]),
        source=row["source"],
        retrieved_at=row["ingested_at"],
        method=method,
    )


def _matches_filters(row: sqlite3.Row, filters: dict[str, Any] | None) -> bool:
    f = filters or {}
    if f.get("account_id") and row["account_id"] not in (None, f["account_id"]):
        return False
    if f.get("doc_type"):
        types = f["doc_type"] if isinstance(f["doc_type"], list) else [f["doc_type"]]
        if row["doc_type"] not in types:
            return False
    if f.get("min_authority") and (row["authority"] or 0) < int(f["min_authority"]):
        return False
    return True


def _cosine(a: list[float], b: list[float]) -> float:
    if len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(y * y for y in b)) or 1.0
    return dot / (na * nb)


def _fts_escape(query: str) -> str:
    """FTS5 MATCH is a query language, so user text must be neutralised."""
    import re

    tokens = re.findall(r"[A-Za-z0-9_]{2,}", query)
    return " OR ".join(f'"{t}"' for t in tokens[:24])
