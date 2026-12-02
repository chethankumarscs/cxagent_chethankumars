"""Human in the loop approval queue, persisted in SQLite.

Approvals expire. An approval is bound to one action, one payload fingerprint and
one requester, so an approved draft email cannot be swapped for a different one
before execution. That binding is the whole point.
"""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field
from datetime import timedelta
from enum import Enum
from typing import Any

from ..util.clock import iso, parse_iso, utcnow
from ..util.ids import new_id, stable_hash
from ..util.log import get_logger

log = get_logger("governance.approvals")


class ApprovalStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"
    EXECUTED = "executed"


@dataclass
class ApprovalRequest:
    id: str
    tenant_id: str
    action: str
    risk_class: str
    payload: dict[str, Any]
    payload_fingerprint: str
    requested_by: str
    summary: str
    status: ApprovalStatus = ApprovalStatus.PENDING
    created_at: str = field(default_factory=iso)
    expires_at: str = ""
    decided_by: list[str] = field(default_factory=list)
    decision_note: str = ""
    dual_control: bool = False
    account_id: str | None = None


class ApprovalStore:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn
        self._init()

    def _init(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS approvals (
                id TEXT PRIMARY KEY,
                tenant_id TEXT NOT NULL,
                account_id TEXT,
                action TEXT NOT NULL,
                risk_class TEXT NOT NULL,
                payload TEXT NOT NULL,
                payload_fingerprint TEXT NOT NULL,
                requested_by TEXT NOT NULL,
                summary TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL,
                expires_at TEXT,
                decided_by TEXT NOT NULL DEFAULT '[]',
                decision_note TEXT DEFAULT '',
                dual_control INTEGER NOT NULL DEFAULT 0
            );
            CREATE INDEX IF NOT EXISTS idx_approvals_tenant_status
                ON approvals(tenant_id, status);
            """
        )
        self.conn.commit()

    @staticmethod
    def fingerprint(action: str, payload: dict[str, Any]) -> str:
        return stable_hash(action, json.dumps(payload, sort_keys=True, default=str), length=32)

    def request(
        self,
        *,
        tenant_id: str,
        action: str,
        risk_class: str,
        payload: dict[str, Any],
        requested_by: str,
        summary: str,
        expiry_minutes: int = 120,
        dual_control: bool = False,
        account_id: str | None = None,
    ) -> ApprovalRequest:
        req = ApprovalRequest(
            id=new_id("apr"),
            tenant_id=tenant_id,
            action=action,
            risk_class=risk_class,
            payload=payload,
            payload_fingerprint=self.fingerprint(action, payload),
            requested_by=requested_by,
            summary=summary,
            expires_at=iso(utcnow() + timedelta(minutes=expiry_minutes)),
            dual_control=dual_control,
            account_id=account_id,
        )
        self.conn.execute(
            "INSERT INTO approvals (id,tenant_id,account_id,action,risk_class,payload,payload_fingerprint,"
            "requested_by,summary,status,created_at,expires_at,decided_by,decision_note,dual_control) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                req.id, req.tenant_id, req.account_id, req.action, req.risk_class,
                json.dumps(req.payload, default=str), req.payload_fingerprint, req.requested_by,
                req.summary, req.status.value, req.created_at, req.expires_at, "[]", "", int(dual_control),
            ),
        )
        self.conn.commit()
        log.info("approval requested %s action=%s risk=%s", req.id, action, risk_class)
        return req

    def decide(self, approval_id: str, *, approver: str, approve: bool, note: str = "") -> ApprovalRequest:
        req = self.get(approval_id)
        if req is None:
            raise KeyError(f"no approval {approval_id}")
        if req.status is not ApprovalStatus.PENDING:
            raise ValueError(f"approval {approval_id} is already {req.status.value}")
        if req.expires_at and parse_iso(req.expires_at) < utcnow():
            self._set_status(approval_id, ApprovalStatus.EXPIRED)
            raise ValueError(f"approval {approval_id} expired at {req.expires_at}")
        if approver == req.requested_by:
            raise PermissionError("the requester cannot approve their own action")
        if approver in req.decided_by:
            raise PermissionError(f"{approver} has already decided on {approval_id}")

        decided = [*req.decided_by, approver]
        if not approve:
            status = ApprovalStatus.REJECTED
        elif req.dual_control and len(decided) < 2:
            status = ApprovalStatus.PENDING
            log.info("approval %s has 1 of 2 required approvals", approval_id)
        else:
            status = ApprovalStatus.APPROVED

        self.conn.execute(
            "UPDATE approvals SET status=?, decided_by=?, decision_note=? WHERE id=?",
            (status.value, json.dumps(decided), note, approval_id),
        )
        self.conn.commit()
        return self.get(approval_id)  # type: ignore[return-value]

    def verify_for_execution(self, approval_id: str, action: str, payload: dict[str, Any]) -> bool:
        """An approval authorises exactly one action with exactly one payload."""
        req = self.get(approval_id)
        if req is None or req.status is not ApprovalStatus.APPROVED:
            return False
        if req.expires_at and parse_iso(req.expires_at) < utcnow():
            self._set_status(approval_id, ApprovalStatus.EXPIRED)
            return False
        if req.action != action:
            log.error("approval %s is for action '%s', not '%s'", approval_id, req.action, action)
            return False
        if req.payload_fingerprint != self.fingerprint(action, payload):
            log.error("approval %s payload fingerprint mismatch, refusing execution", approval_id)
            return False
        return True

    def mark_executed(self, approval_id: str) -> None:
        self._set_status(approval_id, ApprovalStatus.EXECUTED)

    def _set_status(self, approval_id: str, status: ApprovalStatus) -> None:
        self.conn.execute("UPDATE approvals SET status=? WHERE id=?", (status.value, approval_id))
        self.conn.commit()

    def get(self, approval_id: str) -> ApprovalRequest | None:
        row = self.conn.execute("SELECT * FROM approvals WHERE id=?", (approval_id,)).fetchone()
        return self._row(row) if row else None

    def pending(self, tenant_id: str, limit: int = 50) -> list[ApprovalRequest]:
        rows = self.conn.execute(
            "SELECT * FROM approvals WHERE tenant_id=? AND status='pending' ORDER BY created_at DESC LIMIT ?",
            (tenant_id, limit),
        ).fetchall()
        out = []
        for row in rows:
            req = self._row(row)
            if req.expires_at and parse_iso(req.expires_at) < utcnow():
                self._set_status(req.id, ApprovalStatus.EXPIRED)
                continue
            out.append(req)
        return out

    @staticmethod
    def _row(row: sqlite3.Row) -> ApprovalRequest:
        return ApprovalRequest(
            id=row["id"], tenant_id=row["tenant_id"], account_id=row["account_id"],
            action=row["action"], risk_class=row["risk_class"], payload=json.loads(row["payload"]),
            payload_fingerprint=row["payload_fingerprint"], requested_by=row["requested_by"],
            summary=row["summary"], status=ApprovalStatus(row["status"]), created_at=row["created_at"],
            expires_at=row["expires_at"] or "", decided_by=json.loads(row["decided_by"]),
            decision_note=row["decision_note"] or "", dual_control=bool(row["dual_control"]),
        )
