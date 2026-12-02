"""Conflicting information detection.

Real customer knowledge bases contradict themselves constantly: an old SOW says 30
days, the renewal email says 45, a Slack thread says "we agreed on 60". Silently
picking one is the failure mode that destroys trust. This module surfaces the
conflict, ranks the sources, and tells the agent to say so.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from ..util.clock import parse_iso
from .store import ScoredChunk

NUM_WITH_UNIT = re.compile(
    r"(\d[\d,]*(?:\.\d+)?)\s*(days?|hours?|business days?|seats?|users?|licen[cs]es?|%|percent|usd|inr|aed)",
    re.I,
)

AUTHORITY_LABEL = {5: "signed contract or system of record", 4: "formal document", 3: "internal record", 2: "informal note", 1: "chat message"}


@dataclass
class Conflict:
    topic: str
    values: list[dict[str, Any]] = field(default_factory=list)
    recommended: dict[str, Any] | None = None
    reason: str = ""

    def describe(self) -> str:
        opts = "; ".join(f"{v['value']} ({v['source']}, authority {v['authority']})" for v in self.values)
        rec = f" Preferred: {self.recommended['value']} because {self.reason}." if self.recommended else ""
        return f"Conflicting values for {self.topic}: {opts}.{rec}"


def detect_conflicts(chunks: list[ScoredChunk], policy: str = "prefer_recent_authoritative") -> list[Conflict]:
    buckets: dict[str, list[dict[str, Any]]] = {}

    for c in chunks:
        # Headings carry the topic. Chunking lifts them into heading_path, so they must
        # be put back before topic resolution or every clause looks unlabelled.
        prefix = (" > ".join(c.heading_path) + "\n") if c.heading_path else ""
        searchable = prefix + c.text
        for m in NUM_WITH_UNIT.finditer(searchable):
            value, unit = m.group(1), m.group(2).lower().rstrip("s")
            if _is_rate_expression(searchable, m.end()):
                continue
            topic = _topic_for(searchable, m.start(), unit)
            buckets.setdefault(topic, []).append(
                {
                    "value": f"{value} {unit}",
                    "numeric": float(value.replace(",", "")),
                    "source": c.source,
                    "chunk_id": c.chunk_id,
                    "authority": int(c.metadata.get("authority", 3)),
                    "as_of": c.metadata.get("effective_date") or c.retrieved_at,
                    "doc_type": c.metadata.get("doc_type"),
                }
            )

    conflicts: list[Conflict] = []
    for topic, values in buckets.items():
        distinct = {v["numeric"] for v in values}
        distinct_chunks = {v["chunk_id"] for v in values}
        # Two different numbers in the same sentence are usually a range or a rate, not a
        # contradiction. A real conflict shows up across separate passages.
        if len(distinct) < 2 or len(distinct_chunks) < 2 or topic.startswith("unlabelled"):
            continue
        conflict = Conflict(topic=topic, values=values)
        if policy == "prefer_recent_authoritative":
            ranked = sorted(values, key=lambda v: (v["authority"], _ts(v["as_of"])), reverse=True)
            conflict.recommended = ranked[0]
            label = AUTHORITY_LABEL.get(ranked[0]["authority"], "higher authority source")
            conflict.reason = f"it comes from a {label} and is the most recent of those"
        conflicts.append(conflict)
    return conflicts


def _topic_for(text: str, pos: int, unit: str) -> str:
    window = text[max(0, pos - 80) : pos].lower()
    for key in (
        "notice period", "termination", "response time", "resolution", "payment term",
        "onboarding", "implementation", "uptime", "availability", "renewal", "seat", "licence", "license",
        "discount", "training",
    ):
        if key in window:
            return f"{key} ({unit})"
    return f"unlabelled {unit} value"


def _is_rate_expression(text: str, end: int) -> bool:
    """Filter '24 hours a day', '5 days per week' and similar, which are not commitments."""
    tail = text[end : end + 14].lower()
    return any(tail.strip().startswith(s) for s in ("a day", "a week", "a month", "per day", "per week", "per month", "a year"))


def _ts(value: str) -> float:
    try:
        return parse_iso(str(value)).timestamp()
    except Exception:  # noqa: BLE001
        return 0.0
