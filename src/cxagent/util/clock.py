"""Time helpers. The agent is temporally aware, so time handling is centralised."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

_frozen: datetime | None = None


def freeze(dt: datetime) -> None:
    """Freeze time for deterministic tests."""
    global _frozen
    _frozen = dt


def unfreeze() -> None:
    global _frozen
    _frozen = None


def utcnow() -> datetime:
    return _frozen or datetime.now(timezone.utc)


def iso(dt: datetime | None = None) -> str:
    return (dt or utcnow()).astimezone(timezone.utc).isoformat()


def parse_iso(value: str) -> datetime:
    v = value.replace("Z", "+00:00")
    dt = datetime.fromisoformat(v)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def days_between(a: str | datetime, b: str | datetime | None = None) -> int:
    """Whole days from a to b. Negative means a is in the future relative to b."""
    da = parse_iso(a) if isinstance(a, str) else a
    db = (parse_iso(b) if isinstance(b, str) else b) if b is not None else utcnow()
    return (db - da).days


def add_days(dt: datetime, n: int) -> datetime:
    return dt + timedelta(days=n)
