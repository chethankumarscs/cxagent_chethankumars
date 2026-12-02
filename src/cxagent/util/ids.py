"""Identifier helpers. Deterministic where tests need determinism."""
from __future__ import annotations

import hashlib
import uuid


def new_id(prefix: str = "") -> str:
    """Random, collision resistant identifier with an optional semantic prefix."""
    raw = uuid.uuid4().hex[:20]
    return f"{prefix}_{raw}" if prefix else raw


def stable_hash(*parts: object, length: int = 16) -> str:
    """Deterministic hash across runs and processes. Used for chunk ids and dedupe."""
    h = hashlib.sha256()
    for p in parts:
        h.update(str(p).encode("utf-8"))
        h.update(b"\x1f")
    return h.hexdigest()[:length]
