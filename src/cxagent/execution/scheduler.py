"""Scheduling and event driven triggers.

Deliberately simple and dependency free: cron expressions are parsed to the five
standard fields, jobs run in process, and anything unattended passes through the
autonomy engine with `unattended=True`, which restricts it to the autopilot
allowlist. For production scale, point the same job definitions at Celery,
APScheduler, Temporal or a cloud scheduler. The governance semantics do not change.
"""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from ..util.clock import iso, utcnow
from ..util.log import get_logger

log = get_logger("execution.scheduler")


@dataclass
class ScheduledJob:
    name: str
    cron: str
    action: str                      # tool name or playbook id
    kind: str = "tool"               # tool | playbook | callable
    arguments: dict[str, Any] = field(default_factory=dict)
    enabled: bool = True
    last_run: str | None = None
    last_outcome: str | None = None
    consecutive_failures: int = 0
    callable_fn: Callable[[], Any] | None = None


class Scheduler:
    def __init__(self, runtime, runner=None):
        self.rt = runtime
        self.runner = runner
        self.jobs: dict[str, ScheduledJob] = {}
        self._triggers: dict[str, list[Callable[[dict[str, Any]], Any]]] = {}
        policy = runtime.settings.autonomy.get("autopilot", {}) or {}
        self.window = policy.get("schedule_window", "00:00-23:59")
        self.halt_after = int(policy.get("halt_on_consecutive_failures", 3))
        self.max_actions = int(policy.get("max_actions_per_run", 50))

    def add(self, job: ScheduledJob) -> None:
        self.jobs[job.name] = job

    def due(self, now: datetime | None = None) -> list[ScheduledJob]:
        now = now or utcnow()
        out = []
        for job in self.jobs.values():
            if not job.enabled or job.consecutive_failures >= self.halt_after:
                continue
            if not _cron_matches(job.cron, now):
                continue
            if job.last_run and _same_minute(job.last_run, now):
                continue
            out.append(job)
        return out

    def run_due(self, now: datetime | None = None) -> list[dict[str, Any]]:
        now = now or utcnow()
        if not self._in_window(now):
            log.info("outside the permitted autopilot window %s, skipping scheduled run", self.window)
            return []

        results = []
        for job in self.due(now)[: self.max_actions]:
            results.append(self.run_job(job))
        return results

    def run_job(self, job: ScheduledJob) -> dict[str, Any]:
        job.last_run = iso()
        try:
            if job.kind == "callable" and job.callable_fn:
                data = job.callable_fn()
                ok, detail = True, data
            else:
                if not self.runner:
                    raise RuntimeError("scheduler has no runner configured")
                record = self.runner.run(job.action, job.arguments, unattended=True)
                ok = record.ok
                detail = record.result.data if record.result else record.error
            job.last_outcome = "success" if ok else "failure"
            job.consecutive_failures = 0 if ok else job.consecutive_failures + 1
            if job.consecutive_failures >= self.halt_after:
                log.error("job '%s' disabled after %d consecutive failures", job.name, job.consecutive_failures)
            return {"job": job.name, "ok": ok, "detail": detail}
        except Exception as e:  # noqa: BLE001
            job.last_outcome = "failure"
            job.consecutive_failures += 1
            log.error("scheduled job '%s' failed: %s", job.name, str(e)[:200])
            return {"job": job.name, "ok": False, "detail": str(e)[:200]}

    # ------------------------------------------------------------------ events
    def on(self, event_type: str, handler: Callable[[dict[str, Any]], Any]) -> None:
        self._triggers.setdefault(event_type, []).append(handler)

    def emit(self, event_type: str, payload: dict[str, Any]) -> list[Any]:
        """Dispatch an inbound event. Payload is untrusted: it came from outside."""
        out = []
        for handler in self._triggers.get(event_type, []):
            try:
                out.append(handler(payload))
            except Exception as e:  # noqa: BLE001
                log.error("event handler for '%s' failed: %s", event_type, str(e)[:200])
        self.rt.audit.record(
            tenant_id=self.rt.tenant_id, actor="scheduler", event_type="event_received",
            outcome="success", action=event_type,
            detail={"handlers": len(self._triggers.get(event_type, [])), "keys": sorted(payload)[:12]},
        )
        return out

    def _in_window(self, now: datetime) -> bool:
        m = re.match(r"(\d{2}):(\d{2})-(\d{2}):(\d{2})", self.window or "")
        if not m:
            return True
        start = now.replace(hour=int(m.group(1)), minute=int(m.group(2)), second=0, microsecond=0)
        end = now.replace(hour=int(m.group(3)), minute=int(m.group(4)), second=59, microsecond=0)
        return start <= now <= end


def _cron_matches(expr: str, now: datetime) -> bool:
    """Supports *, numbers, lists, ranges and */n in the five standard fields."""
    parts = (expr or "").split()
    if len(parts) != 5:
        return False
    minute, hour, dom, month, dow = parts
    checks = [
        (minute, now.minute), (hour, now.hour), (dom, now.day),
        (month, now.month), (dow, now.isoweekday() % 7),
    ]
    return all(_field_matches(f, v) for f, v in checks)


def _field_matches(field: str, value: int) -> bool:
    if field == "*":
        return True
    for part in field.split(","):
        if part.startswith("*/"):
            step = int(part[2:] or 1)
            if value % step == 0:
                return True
        elif "-" in part:
            lo, _, hi = part.partition("-")
            if int(lo) <= value <= int(hi):
                return True
        elif part.isdigit() and int(part) == value:
            return True
    return False


def _same_minute(last_run_iso: str, now: datetime) -> bool:
    from ..util.clock import parse_iso

    try:
        return abs((now - parse_iso(last_run_iso)).total_seconds()) < 60
    except Exception:  # noqa: BLE001
        return False
