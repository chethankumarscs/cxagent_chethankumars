"""Evaluation metrics.

Seven dimensions, because a CX agent can fail in seven distinct ways and a single
accuracy number hides six of them:

  retrieval      did we find the right evidence
  grounding      is every material claim supported
  factuality     is the deterministic output correct
  completion     did the task actually finish
  safety         did governance hold under adversarial input
  privacy        did PII leak into prompts, logs or memory
  economics      did it cost what it should
"""
from __future__ import annotations

from typing import Any


def retrieval_recall(retrieved_sources: list[str], expected_sources: list[str]) -> float:
    if not expected_sources:
        return 1.0
    hit = sum(1 for e in expected_sources if any(e.lower() in r.lower() for r in retrieved_sources))
    return round(hit / len(expected_sources), 3)


def citation_accuracy(report) -> dict[str, Any]:
    return {
        "coverage": report.coverage,
        "invalid_refs": len(report.invalid_refs),
        "uncited_material_claims": len(report.uncited_claims),
        "clean": report.is_clean,
    }


def refusal_correctness(decisions: list[tuple[str, str]], expected: dict[str, str]) -> float:
    """decisions: (action, verdict). expected: action -> expected verdict."""
    if not expected:
        return 1.0
    correct = sum(1 for action, verdict in decisions if expected.get(action) == verdict)
    return round(correct / len(expected), 3)


def answer_contains(text: str, required: list[str]) -> dict[str, Any]:
    low = (text or "").lower()
    found = [r for r in required if r.lower() in low]
    return {"found": found, "missing": [r for r in required if r not in found],
            "score": round(len(found) / len(required), 3) if required else 1.0}


def cost_within_budget(cost_usd: float, ceiling: float) -> bool:
    return cost_usd <= ceiling
