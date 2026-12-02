"""Canonical account store.

Accounts arrive from connectors in vendor shapes and land here in one canonical
shape. The store is the single source the domain engine reads from, which is what
keeps health scoring identical whether the data came from Salesforce, a CSV or an
internal warehouse.
"""
from __future__ import annotations

import json
import sqlite3
from typing import Any

from .util.clock import iso
from .util.log import get_logger

log = get_logger("accounts")


class AccountStore:
    def __init__(self, conn: sqlite3.Connection, tenant_id: str):
        self.conn = conn
        self.tenant_id = tenant_id
        self._init()

    def _init(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS accounts (
                account_id TEXT NOT NULL,
                tenant_id TEXT NOT NULL,
                name TEXT,
                segment TEXT,
                lifecycle_stage TEXT,
                arr REAL,
                renewal_date TEXT,
                owner TEXT,
                record TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (tenant_id, account_id)
            );
            CREATE INDEX IF NOT EXISTS idx_accounts_renewal ON accounts(tenant_id, renewal_date);
            CREATE TABLE IF NOT EXISTS health_history (
                tenant_id TEXT NOT NULL,
                account_id TEXT NOT NULL,
                score REAL NOT NULL,
                band TEXT NOT NULL,
                dimensions TEXT NOT NULL,
                computed_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_health_hist ON health_history(tenant_id, account_id, computed_at);
            """
        )
        self.conn.commit()

    def upsert(self, record: dict[str, Any]) -> str:
        account_id = str(record.get("account_id") or record.get("id") or "")
        if not account_id:
            raise ValueError("account record has no account_id")
        prior = self.get(account_id)
        if prior:
            merged = {**prior, **{k: v for k, v in record.items() if v is not None}}
        else:
            merged = dict(record)
        merged["account_id"] = account_id

        self.conn.execute(
            "INSERT OR REPLACE INTO accounts (account_id,tenant_id,name,segment,lifecycle_stage,arr,"
            "renewal_date,owner,record,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (account_id, self.tenant_id, merged.get("name"), merged.get("segment"),
             merged.get("lifecycle_stage"), _f(merged.get("arr")), merged.get("renewal_date"),
             merged.get("owner"), json.dumps(merged, default=str), iso()),
        )
        self.conn.commit()
        return account_id

    def get(self, account_id: str) -> dict[str, Any] | None:
        row = self.conn.execute(
            "SELECT record FROM accounts WHERE tenant_id=? AND account_id=?", (self.tenant_id, account_id)
        ).fetchone()
        return json.loads(row["record"]) if row else None

    def all(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT record FROM accounts WHERE tenant_id=? ORDER BY arr DESC", (self.tenant_id,)
        ).fetchall()
        return [json.loads(r["record"]) for r in rows]

    def count(self) -> int:
        return self.conn.execute(
            "SELECT COUNT(*) c FROM accounts WHERE tenant_id=?", (self.tenant_id,)
        ).fetchone()["c"]

    def record_health(self, account_id: str, health) -> None:
        self.conn.execute(
            "INSERT INTO health_history (tenant_id,account_id,score,band,dimensions,computed_at) "
            "VALUES (?,?,?,?,?,?)",
            (self.tenant_id, account_id, health.score, health.band,
             json.dumps([d.__dict__ for d in health.dimensions], default=str), iso()),
        )
        # previous_score is the score from the PRIOR snapshot, never the one just taken.
        # Setting it to the new score here would zero out the trend the moment health is
        # refreshed, which is what made every account read "down 0 pts" after a sync.
        history = self.conn.execute(
            "SELECT score FROM health_history WHERE tenant_id=? AND account_id=? "
            "ORDER BY computed_at DESC LIMIT 2",
            (self.tenant_id, account_id),
        ).fetchall()
        if len(history) >= 2:
            acct = self.get(account_id)
            if acct is not None:
                acct["previous_score"] = history[1]["score"]
                self.upsert(acct)
        self.conn.commit()

    def health_history(self, account_id: str, limit: int = 12) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT score, band, computed_at FROM health_history WHERE tenant_id=? AND account_id=? "
            "ORDER BY computed_at DESC LIMIT ?",
            (self.tenant_id, account_id, limit),
        ).fetchall()
        return [dict(r) for r in rows]

    def erase(self, account_id: str) -> None:
        self.conn.execute("DELETE FROM accounts WHERE tenant_id=? AND account_id=?", (self.tenant_id, account_id))
        self.conn.execute("DELETE FROM health_history WHERE tenant_id=? AND account_id=?", (self.tenant_id, account_id))
        self.conn.commit()


class DraftStore:
    """Drafts are the output of copilot mode: real artefacts, never auto delivered."""

    def __init__(self, conn: sqlite3.Connection, tenant_id: str):
        self.conn = conn
        self.tenant_id = tenant_id
        conn.execute(
            "CREATE TABLE IF NOT EXISTS drafts (id TEXT PRIMARY KEY, tenant_id TEXT NOT NULL, "
            "kind TEXT NOT NULL, payload TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'draft', "
            "created_at TEXT NOT NULL)"
        )
        conn.commit()

    def create(self, kind: str, payload: dict[str, Any]) -> str:
        from .util.ids import new_id

        draft_id = new_id("drf")
        self.conn.execute(
            "INSERT INTO drafts (id,tenant_id,kind,payload,status,created_at) VALUES (?,?,?,?,?,?)",
            (draft_id, self.tenant_id, kind, json.dumps(payload, default=str), "draft", iso()),
        )
        self.conn.commit()
        return draft_id

    def get(self, draft_id: str) -> dict[str, Any] | None:
        row = self.conn.execute(
            "SELECT * FROM drafts WHERE id=? AND tenant_id=?", (draft_id, self.tenant_id)
        ).fetchone()
        if not row:
            return None
        return {"id": row["id"], "kind": row["kind"], "payload": json.loads(row["payload"]),
                "status": row["status"], "created_at": row["created_at"]}

    def list(self, limit: int = 25) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT id, kind, status, created_at FROM drafts WHERE tenant_id=? ORDER BY created_at DESC LIMIT ?",
            (self.tenant_id, limit),
        ).fetchall()
        return [dict(r) for r in rows]


def _f(v: Any) -> float | None:
    try:
        return float(v) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None
