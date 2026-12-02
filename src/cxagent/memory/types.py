"""Memory record types.

Four memory kinds, each with different write rules, because conflating them is how
agents end up confidently repeating something a customer said once, in anger, eight
months ago, as if it were policy.

  working    in session scratch, never persisted
  episodic   what happened and when, append only, written automatically
  semantic   durable facts, written only after approval, superseded not overwritten
  procedural how this organisation works, changed only through playbook edits or
             an approved learning event
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from ..util.clock import iso


class MemoryKind(str, Enum):
    WORKING = "working"
    EPISODIC = "episodic"
    SEMANTIC = "semantic"
    PROCEDURAL = "procedural"


class Confidence(str, Enum):
    STATED = "stated"        # the human or a system of record said it
    OBSERVED = "observed"    # the system watched it happen
    INFERRED = "inferred"    # the agent concluded it, needs approval to persist


@dataclass
class MemoryRecord:
    id: str
    tenant_id: str
    kind: MemoryKind
    content: str
    account_id: str | None = None
    subject: str | None = None          # what this is about: account, person, process
    confidence: Confidence = Confidence.STATED
    source: str = ""
    created_at: str = field(default_factory=iso)
    valid_from: str | None = None
    valid_until: str | None = None      # set when superseded, never deleted
    superseded_by: str | None = None
    approved_by: str | None = None
    importance: float = 0.5
    access_count: int = 0
    last_accessed: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def is_current(self) -> bool:
        return self.valid_until is None and self.superseded_by is None
