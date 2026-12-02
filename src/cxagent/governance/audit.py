"""Append only, hash chained audit log.

Each entry stores the hash of the previous entry, so any tampering breaks the chain
and `verify_chain` detects it. The log is never updated or deleted by application
code. `modify_audit_log` and `disable_audit_logging` are on the hard stop list in
config/autonomy.yaml.
"""
from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable
from typing import Any

from ..util.clock import iso
from ..util.ids import new_id, stable_hash
from ..util.log import get_logger, redact

log = get_logger("governance.audit")

GENESIS = "0" * 64


class AuditLog:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn
        self._init()

    def _init(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS audit_log (
                id TEXT PRIMARY KEY,
                seq INTEGER,
                tenant_id TEXT NOT NULL,
                actor TEXT NOT NULL,
                actor_type TEXT NOT NULL,
                event_type TEXT NOT NULL,
                action TEXT,
                account_id TEXT,
                outcome TEXT NOT NULL,
                detail TEXT NOT NULL,
                prev_hash TEXT NOT NULL,
                entry_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_audit_tenant_time ON audit_log(tenant_id, created_at);
            CREATE INDEX IF NOT EXISTS idx_audit_account ON audit_log(account_id);
            """
        )
        self.conn.commit()

    def record(
        self,
        *,
        tenant_id: str,
        actor: str,
        event_type: str,
        outcome: str,
        actor_type: str = "agent",
        action: str | None = None,
        account_id: str | None = None,
        detail: dict[str, Any] | None = None,
    ) -> str:
        row = self.conn.execute(
            "SELECT entry_hash, seq FROM audit_log WHERE tenant_id=? ORDER BY seq DESC LIMIT 1",
            (tenant_id,),
        ).fetchone()
        prev_hash = row["entry_hash"] if row else GENESIS
        seq = (row["seq"] + 1) if row else 1

        entry_id = new_id("aud")
        created = iso()
        detail_json = redact(json.dumps(detail or {}, default=str, sort_keys=True))
        entry_hash = stable_hash(
            prev_hash, tenant_id, actor, actor_type, event_type, action or "",
            account_id or "", outcome, detail_json, created, length=64,
        )
        self.conn.execute(
            "INSERT INTO audit_log (id,seq,tenant_id,actor,actor_type,event_type,action,account_id,"
            "outcome,detail,prev_hash,entry_hash,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (entry_id, seq, tenant_id, actor, actor_type, event_type, action, account_id,
             outcome, detail_json, prev_hash, entry_hash, created),
        )
        self.conn.commit()
        return entry_id

    def verify_chain(self, tenant_id: str) -> tuple[bool, str]:
        prev = GENESIS
        rows = self.conn.execute(
            "SELECT * FROM audit_log WHERE tenant_id=? ORDER BY seq ASC", (tenant_id,)
        ).fetchall()
        for row in rows:
            expected = stable_hash(
                prev, row["tenant_id"], row["actor"], row["actor_type"], row["event_type"],
                row["action"] or "", row["account_id"] or "", row["outcome"], row["detail"],
                row["created_at"], length=64,
            )
            if row["prev_hash"] != prev:
                return False, f"broken link at seq {row['seq']}: prev_hash mismatch"
            if row["entry_hash"] != expected:
                return False, f"tampered entry at seq {row['seq']}: hash mismatch"
            prev = row["entry_hash"]
        return True, f"chain intact across {len(rows)} entries"

    def query(
        self, tenant_id: str, *, account_id: str | None = None, event_type: str | None = None, limit: int = 100
    ) -> list[dict[str, Any]]:
        sql = "SELECT * FROM audit_log WHERE tenant_id=?"
        params: list[Any] = [tenant_id]
        if account_id:
            sql += " AND account_id=?"
            params.append(account_id)
        if event_type:
            sql += " AND event_type=?"
            params.append(event_type)
        sql += " ORDER BY seq DESC LIMIT ?"
        params.append(limit)
        return [dict(r) for r in self.conn.execute(sql, params).fetchall()]

    def export(self, tenant_id: str) -> Iterable[dict[str, Any]]:
        for row in self.conn.execute(
            "SELECT * FROM audit_log WHERE tenant_id=? ORDER BY seq ASC", (tenant_id,)
        ):
            yield dict(row)
