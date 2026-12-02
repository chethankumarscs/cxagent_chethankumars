"""Citation enforcement and verification.

The rule from CLAUDE.md is that no material claim ships without evidence. This module
makes that checkable: it extracts [E1] style references from generated text, verifies
each one resolves to a retrieved chunk, and flags sentences that contain numbers,
dates or named commitments but carry no citation. Those are exactly the sentences
where hallucination is expensive.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

REF_PATTERN = re.compile(r"\[E(\d+)\]")
NUMERIC = re.compile(r"\b\d[\d,.]*\s*(?:%|percent|usd|inr|aed|sar|qar|k|m|seats?|users?|days?|hours?)?\b", re.I)
DATE_LIKE = re.compile(r"\b(?:\d{4}-\d{2}-\d{2}|\d{1,2}\s+\w+\s+\d{4}|Q[1-4]\s*(?:FY)?\d{2,4})\b", re.I)
COMMITMENT = re.compile(r"\b(?:we will|will be delivered|committed|guaranteed|sla|by end of|deadline)\b", re.I)


@dataclass
class Citation:
    ref: str
    chunk_id: str
    source: str
    as_of: str
    authority: int = 3


@dataclass
class CitationReport:
    citations: list[Citation] = field(default_factory=list)
    invalid_refs: list[str] = field(default_factory=list)
    uncited_claims: list[str] = field(default_factory=list)
    coverage: float = 0.0

    @property
    def is_clean(self) -> bool:
        return not self.invalid_refs and not self.uncited_claims


class CitationBuilder:
    def __init__(self, reference_map: dict[str, dict[str, Any]]):
        self.refs = reference_map

    def verify(self, text: str) -> CitationReport:
        report = CitationReport()
        seen: set[str] = set()

        for m in REF_PATTERN.finditer(text):
            ref = f"E{m.group(1)}"
            if ref in self.refs:
                if ref not in seen:
                    info = self.refs[ref]
                    report.citations.append(
                        Citation(ref, info["chunk_id"], info["source"], str(info.get("as_of", "")),
                                 int(info.get("authority", 3)))
                    )
                    seen.add(ref)
            elif ref not in report.invalid_refs:
                report.invalid_refs.append(ref)

        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
        risky = [s for s in sentences if _is_material(s)]
        cited = [s for s in risky if REF_PATTERN.search(s)]
        report.uncited_claims = [s for s in risky if not REF_PATTERN.search(s)][:10]
        report.coverage = round(len(cited) / len(risky), 3) if risky else 1.0
        return report

    def render_footnotes(self, report: CitationReport) -> str:
        if not report.citations:
            return ""
        lines = ["Sources:"]
        for c in report.citations:
            lines.append(f"  [{c.ref}] {c.source} (as of {c.as_of[:10]})")
        return "\n".join(lines)


def _is_material(sentence: str) -> bool:
    """A sentence is material if being wrong about it costs something."""
    if len(sentence) < 25:
        return False
    if sentence.lstrip().startswith(("Recommended action", "Watch for", "Gaps", "Next step")):
        return False
    hedged = re.search(r"\b(?:assumption|i do not know|unknown|not available|cannot confirm)\b", sentence, re.I)
    if hedged:
        return False
    return bool(NUMERIC.search(sentence) or DATE_LIKE.search(sentence) or COMMITMENT.search(sentence))
