"""Memory manager.

Implements the write rules from AGENTS.md section 9 in code:

  * episodic writes are automatic and append only
  * semantic writes require an approval event, and supersede rather than overwrite
  * procedural writes require an approval event and record what changed and why
  * every read updates access statistics, which drives decay and consolidation
  * retention and erasure are enforced here, not left to a cleanup script nobody runs
"""
from __future__ import annotations

import json
import sqlite3
from typing import Any

from ..util.clock import days_between, iso
from ..util.ids import new_id
from ..util.log import get_logger
from .types import Confidence, MemoryKind, MemoryRecord

log = get_logger("memory")


class MemoryManager:
    def __init__(self, conn: sqlite3.Connection, tenant_id: str, audit=None, retention_days: int = 1095):
        self.conn = conn
        self.tenant_id = tenant_id
        self.audit = audit
        self.retention_days = retention_days
        self._working: dict[str, list[MemoryRecord]] = {}
        self._init()

    def _init(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS memory (
                id TEXT PRIMARY KEY,
                tenant_id TEXT NOT NULL,
                account_id TEXT,
                kind TEXT NOT NULL,
                subject TEXT,
                content TEXT NOT NULL,
                confidence TEXT NOT NULL,
                source TEXT,
                created_at TEXT NOT NULL,
                valid_from TEXT,
                valid_until TEXT,
                superseded_by TEXT,
                approved_by TEXT,
                importance REAL NOT NULL DEFAULT 0.5,
                access_count INTEGER NOT NULL DEFAULT 0,
                last_accessed TEXT,
                metadata TEXT NOT NULL DEFAULT '{}'
            );
            CREATE INDEX IF NOT EXISTS idx_mem_lookup ON memory(tenant_id, kind, account_id);
            CREATE INDEX IF NOT EXISTS idx_mem_subject ON memory(tenant_id, subject);
            CREATE TABLE IF NOT EXISTS memory_candidates (
                id TEXT PRIMARY KEY,
                tenant_id TEXT NOT NULL,
                account_id TEXT,
                kind TEXT NOT NULL,
                subject TEXT,
                content TEXT NOT NULL,
                evidence TEXT NOT NULL DEFAULT '[]',
                proposed_at TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                reviewed_by TEXT,
                review_note TEXT
            );
            """
        )
        self.conn.commit()

    # ------------------------------------------------------------- working
    def remember_working(self, session_id: str, content: str, **meta: Any) -> MemoryRecord:
        rec = MemoryRecord(
            id=new_id("wm"), tenant_id=self.tenant_id, kind=MemoryKind.WORKING,
            content=content, metadata=meta,
        )
        self._working.setdefault(session_id, []).append(rec)
        return rec

    def working(self, session_id: str, limit: int = 40) -> list[MemoryRecord]:
        return self._working.get(session_id, [])[-limit:]

    def clear_working(self, session_id: str) -> None:
        self._working.pop(session_id, None)

    # ------------------------------------------------------------- episodic
    def record_episode(
        self,
        content: str,
        *,
        account_id: str | None = None,
        subject: str | None = None,
        source: str = "agent",
        importance: float = 0.5,
        **metadata: Any,
    ) -> MemoryRecord:
        rec = MemoryRecord(
            id=new_id("ep"), tenant_id=self.tenant_id, kind=MemoryKind.EPISODIC, content=content,
            account_id=account_id, subject=subject, confidence=Confidence.OBSERVED,
            source=source, importance=importance, metadata=metadata,
        )
        self._insert(rec)
        return rec

    # ------------------------------------------------------------- semantic
    def propose_fact(
        self, content: str, *, account_id: str | None = None, subject: str | None = None, evidence: list[str] | None = None
    ) -> str:
        """Inferences never enter durable memory directly. They queue for review."""
        cand_id = new_id("mc")
        self.conn.execute(
            "INSERT INTO memory_candidates (id,tenant_id,account_id,kind,subject,content,evidence,proposed_at) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (cand_id, self.tenant_id, account_id, MemoryKind.SEMANTIC.value, subject, content,
             json.dumps(evidence or []), iso()),
        )
        self.conn.commit()
        return cand_id

    def review_candidate(self, candidate_id: str, *, approve: bool, reviewer: str, note: str = "") -> MemoryRecord | None:
        row = self.conn.execute(
            "SELECT * FROM memory_candidates WHERE id=? AND tenant_id=?", (candidate_id, self.tenant_id)
        ).fetchone()
        if not row:
            raise KeyError(f"no memory candidate {candidate_id}")
        status = "approved" if approve else "rejected"
        self.conn.execute(
            "UPDATE memory_candidates SET status=?, reviewed_by=?, review_note=? WHERE id=?",
            (status, reviewer, note, candidate_id),
        )
        self.conn.commit()
        if not approve:
            return None
        return self.write_fact(
            row["content"], account_id=row["account_id"], subject=row["subject"],
            approved_by=reviewer, source=f"candidate:{candidate_id}", confidence=Confidence.INFERRED,
        )

    def write_fact(
        self,
        content: str,
        *,
        account_id: str | None = None,
        subject: str | None = None,
        approved_by: str,
        source: str = "human",
        confidence: Confidence = Confidence.STATED,
        importance: float = 0.6,
        valid_from: str | None = None,
        **metadata: Any,
    ) -> MemoryRecord:
        """Write a durable fact. Supersedes any current fact on the same subject."""
        if not approved_by:
            raise PermissionError("semantic memory requires an approver, see AGENTS.md section 9")

        rec = MemoryRecord(
            id=new_id("sm"), tenant_id=self.tenant_id, kind=MemoryKind.SEMANTIC, content=content,
            account_id=account_id, subject=subject, confidence=confidence, source=source,
            approved_by=approved_by, importance=importance, valid_from=valid_from or iso(),
            metadata=metadata,
        )

        if subject:
            prior = self.conn.execute(
                "SELECT id FROM memory WHERE tenant_id=? AND kind='semantic' AND subject=? "
                "AND (account_id IS ? OR account_id=?) AND valid_until IS NULL",
                (self.tenant_id, subject, account_id, account_id),
            ).fetchall()
            for p in prior:
                self.conn.execute(
                    "UPDATE memory SET valid_until=?, superseded_by=? WHERE id=?", (iso(), rec.id, p["id"])
                )
            if prior:
                log.info("fact on subject '%s' supersedes %d earlier record(s)", subject, len(prior))

        self._insert(rec)
        if self.audit:
            self.audit.record(
                tenant_id=self.tenant_id, actor=approved_by, actor_type="human",
                event_type="memory_write", outcome="success", account_id=account_id,
                detail={"kind": "semantic", "subject": subject, "memory_id": rec.id},
            )
        return rec

    # ------------------------------------------------------------- procedural
    def write_procedure(self, name: str, content: str, *, approved_by: str, reason: str) -> MemoryRecord:
        rec = MemoryRecord(
            id=new_id("pm"), tenant_id=self.tenant_id, kind=MemoryKind.PROCEDURAL, content=content,
            subject=name, confidence=Confidence.STATED, source="playbook_update",
            approved_by=approved_by, importance=0.9, metadata={"reason": reason},
        )
        self.conn.execute(
            "UPDATE memory SET valid_until=?, superseded_by=? WHERE tenant_id=? AND kind='procedural' "
            "AND subject=? AND valid_until IS NULL",
            (iso(), rec.id, self.tenant_id, name),
        )
        self._insert(rec)
        if self.audit:
            self.audit.record(
                tenant_id=self.tenant_id, actor=approved_by, actor_type="human",
                event_type="procedure_update", outcome="success",
                detail={"procedure": name, "reason": reason},
            )
        return rec

    # ------------------------------------------------------------- read
    def recall(
        self,
        *,
        kinds: list[MemoryKind] | None = None,
        account_id: str | None = None,
        subject: str | None = None,
        query: str | None = None,
        current_only: bool = True,
        limit: int = 25,
    ) -> list[MemoryRecord]:
        sql = "SELECT * FROM memory WHERE tenant_id=?"
        params: list[Any] = [self.tenant_id]
        if kinds:
            sql += f" AND kind IN ({','.join('?' * len(kinds))})"
            params.extend(k.value for k in kinds)
        if account_id:
            sql += " AND (account_id=? OR account_id IS NULL)"
            params.append(account_id)
        if subject:
            sql += " AND subject=?"
            params.append(subject)
        if query:
            sql += " AND content LIKE ?"
            params.append(f"%{query}%")
        if current_only:
            sql += " AND valid_until IS NULL"
        sql += " ORDER BY importance DESC, created_at DESC LIMIT ?"
        params.append(limit)

        rows = self.conn.execute(sql, params).fetchall()
        out = [self._row(r) for r in rows]
        self._touch([r.id for r in out])
        return out

    def timeline(self, account_id: str, limit: int = 50) -> list[MemoryRecord]:
        rows = self.conn.execute(
            "SELECT * FROM memory WHERE tenant_id=? AND account_id=? AND kind='episodic' "
            "ORDER BY created_at DESC LIMIT ?",
            (self.tenant_id, account_id, limit),
        ).fetchall()
        return [self._row(r) for r in rows]

    def history(self, subject: str, account_id: str | None = None) -> list[MemoryRecord]:
        """Full history of a fact including superseded versions. Temporal awareness."""
        rows = self.conn.execute(
            "SELECT * FROM memory WHERE tenant_id=? AND subject=? AND (? IS NULL OR account_id=?) "
            "ORDER BY created_at ASC",
            (self.tenant_id, subject, account_id, account_id),
        ).fetchall()
        return [self._row(r) for r in rows]

    def pending_candidates(self, limit: int = 50) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM memory_candidates WHERE tenant_id=? AND status='pending' "
            "ORDER BY proposed_at DESC LIMIT ?",
            (self.tenant_id, limit),
        ).fetchall()
        return [dict(r) for r in rows]

    # ------------------------------------------------------------- maintenance
    def consolidate(self, account_id: str, *, min_episodes: int = 5) -> list[str]:
        """Propose semantic facts from repeated episodic patterns.

        Deliberately conservative: it proposes, a human disposes. Repetition is the
        only pattern trusted here, because a single event is an anecdote.
        """
        rows = self.conn.execute(
            "SELECT subject, COUNT(*) n FROM memory WHERE tenant_id=? AND account_id=? AND kind='episodic' "
            "AND subject IS NOT NULL GROUP BY subject HAVING n >= ?",
            (self.tenant_id, account_id, min_episodes),
        ).fetchall()
        proposed = []
        for row in rows:
            existing = self.conn.execute(
                "SELECT 1 FROM memory_candidates WHERE tenant_id=? AND subject=? AND status='pending'",
                (self.tenant_id, row["subject"]),
            ).fetchone()
            if existing:
                continue
            proposed.append(
                self.propose_fact(
                    f"Recurring pattern observed {row['n']} times on subject '{row['subject']}'. "
                    "Review whether this is now a durable characteristic of the account.",
                    account_id=account_id, subject=row["subject"],
                )
            )
        return proposed

    def apply_retention(self) -> int:
        """Delete episodic memory past the retention window. Semantic and procedural persist."""
        cutoff_days = self.retention_days
        rows = self.conn.execute(
            "SELECT id, created_at FROM memory WHERE tenant_id=? AND kind='episodic'", (self.tenant_id,)
        ).fetchall()
        stale = [r["id"] for r in rows if days_between(r["created_at"]) > cutoff_days]
        for mid in stale:
            self.conn.execute("DELETE FROM memory WHERE id=?", (mid,))
        self.conn.commit()
        if stale:
            log.info("retention removed %d episodic records older than %d days", len(stale), cutoff_days)
        return len(stale)

    def erase_account(self, account_id: str, *, requested_by: str) -> int:
        """Right to erasure. Removes all memory for an account and audits the removal."""
        n = self.conn.execute(
            "SELECT COUNT(*) c FROM memory WHERE tenant_id=? AND account_id=?", (self.tenant_id, account_id)
        ).fetchone()["c"]
        self.conn.execute("DELETE FROM memory WHERE tenant_id=? AND account_id=?", (self.tenant_id, account_id))
        self.conn.execute(
            "DELETE FROM memory_candidates WHERE tenant_id=? AND account_id=?", (self.tenant_id, account_id)
        )
        self.conn.commit()
        if self.audit:
            self.audit.record(
                tenant_id=self.tenant_id, actor=requested_by, actor_type="human", event_type="erasure",
                outcome="success", account_id=account_id, detail={"records_removed": n},
            )
        return n

    # ------------------------------------------------------------- internals
    def _insert(self, rec: MemoryRecord) -> None:
        self.conn.execute(
            "INSERT INTO memory (id,tenant_id,account_id,kind,subject,content,confidence,source,created_at,"
            "valid_from,valid_until,superseded_by,approved_by,importance,access_count,last_accessed,metadata) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (rec.id, rec.tenant_id, rec.account_id, rec.kind.value, rec.subject, rec.content,
             rec.confidence.value, rec.source, rec.created_at, rec.valid_from, rec.valid_until,
             rec.superseded_by, rec.approved_by, rec.importance, rec.access_count, rec.last_accessed,
             json.dumps(rec.metadata, default=str)),
        )
        self.conn.commit()

    def _touch(self, ids: list[str]) -> None:
        if not ids:
            return
        now = iso()
        self.conn.executemany(
            "UPDATE memory SET access_count = access_count + 1, last_accessed=? WHERE id=?",
            [(now, i) for i in ids],
        )
        self.conn.commit()

    @staticmethod
    def _row(row: sqlite3.Row) -> MemoryRecord:
        return MemoryRecord(
            id=row["id"], tenant_id=row["tenant_id"], account_id=row["account_id"],
            kind=MemoryKind(row["kind"]), subject=row["subject"], content=row["content"],
            confidence=Confidence(row["confidence"]), source=row["source"] or "",
            created_at=row["created_at"], valid_from=row["valid_from"], valid_until=row["valid_until"],
            superseded_by=row["superseded_by"], approved_by=row["approved_by"],
            importance=row["importance"], access_count=row["access_count"],
            last_accessed=row["last_accessed"], metadata=json.loads(row["metadata"]),
        )
