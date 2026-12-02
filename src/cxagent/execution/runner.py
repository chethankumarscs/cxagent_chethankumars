"""Tool execution with governance, retries, verification and audit.

Every tool call in the system goes through `ToolRunner.run`. The order of operations
is deliberate and must not be rearranged:

    RBAC -> autonomy -> approval binding -> dry run (if supported) -> execute
         -> verify -> audit -> return

Governance happens before execution, never after, and the audit entry is written
whether the call succeeded or failed.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

from ..governance.autonomy import Verdict
from ..governance.rbac import RBAC
from ..tools.registry import ToolResult
from ..util.clock import iso
from ..util.ids import new_id
from ..util.log import get_logger

log = get_logger("execution.runner")


@dataclass
class ExecutionRecord:
    id: str
    tool: str
    arguments: dict[str, Any]
    verdict: str
    result: ToolResult | None = None
    approval_id: str | None = None
    attempts: int = 0
    duration_ms: int = 0
    started_at: str = field(default_factory=iso)
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.result is not None and self.result.ok


class ApprovalRequired(Exception):
    def __init__(self, approval_id: str, summary: str):
        super().__init__(f"approval required: {summary}")
        self.approval_id = approval_id
        self.summary = summary


class ToolRunner:
    def __init__(self, runtime, principal=None, max_retries: int = 2):
        self.rt = runtime
        self.principal = principal or runtime.principal
        self.max_retries = max_retries
        self.history: list[ExecutionRecord] = []

    def run(
        self,
        tool_name: str,
        arguments: dict[str, Any] | None = None,
        *,
        approval_id: str | None = None,
        unattended: bool = False,
        account_id: str | None = None,
        dry_run: bool = False,
    ) -> ExecutionRecord:
        args = dict(arguments or {})
        account = account_id or args.get("account_id")
        record = ExecutionRecord(id=new_id("exe"), tool=tool_name, arguments=args, verdict="pending")

        try:
            tool = self.rt.tools.get(tool_name)
        except KeyError as e:
            record.verdict, record.error = "error", str(e)
            self.history.append(record)
            return record

        # 1. RBAC
        try:
            for scope in tool.scopes:
                RBAC.check(self.principal, scope)
            if account:
                RBAC.assert_account(self.principal, self.rt.tenant_id, account)
        except PermissionError as e:
            record.verdict, record.error = "denied", str(e)
            self._audit(record, "denied", account)
            self.history.append(record)
            return record

        # 2. Autonomy
        decision = self.rt.autonomy.evaluate(
            tool_name, declared_class=tool.risk, account_id=account,
            has_approval=bool(approval_id), unattended=unattended,
        )
        record.verdict = decision.verdict.value

        if decision.verdict is Verdict.DENY:
            record.error = decision.reason
            self._audit(record, "denied", account)
            self.history.append(record)
            return record

        if decision.verdict is Verdict.NEEDS_APPROVAL:
            req = self.rt.approvals.request(
                tenant_id=self.rt.tenant_id, action=tool_name, risk_class=decision.risk_class,
                payload=args, requested_by=self.principal.id,
                summary=f"{tool.description[:120]} (args: {_summarise(args)})",
                dual_control=decision.requires_dual_control, account_id=account,
            )
            record.approval_id = req.id
            record.error = decision.reason
            self._audit(record, "approval_requested", account)
            self.history.append(record)
            return record

        # 3. Approval binding
        if approval_id and not self.rt.approvals.verify_for_execution(approval_id, tool_name, args):
            record.verdict, record.error = "denied", "approval does not authorise this exact action and payload"
            self._audit(record, "denied", account)
            self.history.append(record)
            return record
        record.approval_id = approval_id

        # 4. Execute with retries
        started = time.time()
        last_error: str | None = None
        for attempt in range(1, self.max_retries + 2):
            record.attempts = attempt
            try:
                if dry_run and tool.supports_dry_run:
                    record.result = ToolResult(True, {"dry_run": True, "would_run": tool_name, "arguments": args})
                    break
                record.result = tool.handler(**args)
                if record.result.ok:
                    break
                last_error = record.result.error
                if not _is_transient(last_error):
                    break
            except TypeError as e:
                record.result = ToolResult(False, error=f"invalid arguments for '{tool_name}': {e}")
                break
            except Exception as e:  # noqa: BLE001
                last_error = str(e)[:300]
                record.result = ToolResult(False, error=last_error)
                if attempt <= self.max_retries and _is_transient(last_error):
                    time.sleep(min(2 ** attempt, 8))
                    continue
                break

        record.duration_ms = int((time.time() - started) * 1000)
        record.error = record.error or (record.result.error if record.result and not record.result.ok else None)

        # 5. Verify and audit
        outcome = "success" if record.ok else "failure"
        if record.ok and approval_id:
            self.rt.approvals.mark_executed(approval_id)
        self._audit(record, outcome, account)
        self.history.append(record)
        return record

    def _audit(self, record: ExecutionRecord, outcome: str, account_id: str | None) -> None:
        self.rt.audit.record(
            tenant_id=self.rt.tenant_id, actor=self.principal.id,
            actor_type="human" if self.principal.is_human else "agent",
            event_type="tool_execution", action=record.tool, outcome=outcome, account_id=account_id,
            detail={
                "execution_id": record.id, "verdict": record.verdict, "attempts": record.attempts,
                "duration_ms": record.duration_ms, "approval_id": record.approval_id,
                "error": record.error, "arguments": _summarise(record.arguments),
            },
        )


def _is_transient(error: str | None) -> bool:
    if not error:
        return False
    low = error.lower()
    return any(s in low for s in ("timeout", "timed out", "429", "503", "502", "connection", "temporarily"))


def _summarise(args: dict[str, Any], limit: int = 240) -> str:
    out = ", ".join(f"{k}={str(v)[:60]}" for k, v in args.items())
    return out[:limit]
