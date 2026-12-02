"""Business value and ROI measurement.

The discipline this encodes: a value claim has four parts, and a claim missing any
of them will not survive a CFO conversation.

  1. A baseline, measured before or at the start.
  2. A current measurement, from a source the customer trusts.
  3. An attribution argument, honest about what else changed.
  4. A monetary translation the customer's finance function recognises.

This module computes 2 and 4, and forces 1 and 3 to be explicit rather than assumed.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class OutcomeResult:
    name: str
    metric: str
    baseline: float | None
    target: float | None
    actual: float | None
    direction: str = "increase"            # increase | decrease
    attainment: float | None = None
    status: str = "unknown"
    monetary_value: float | None = None
    attribution_note: str = ""
    evidence_source: str = ""

    @property
    def is_evidenced(self) -> bool:
        return self.actual is not None and bool(self.evidence_source)


@dataclass
class ValueRealisation:
    account_id: str
    outcomes: list[OutcomeResult] = field(default_factory=list)
    total_value: float = 0.0
    investment: float = 0.0
    roi_ratio: float | None = None
    payback_months: float | None = None
    evidence_gaps: list[str] = field(default_factory=list)
    confidence: str = "low"

    def summary(self) -> str:
        lines = []
        for o in self.outcomes:
            att = f"{o.attainment:.0%}" if o.attainment is not None else "not measured"
            lines.append(f"  {o.name}: {att} of target ({o.status})")
        if self.roi_ratio is not None:
            lines.append(f"  Value {self.total_value:,.0f} against investment {self.investment:,.0f}, "
                         f"ratio {self.roi_ratio:.1f}x")
        if self.payback_months is not None:
            lines.append(f"  Payback in {self.payback_months:.1f} months")
        for gap in self.evidence_gaps:
            lines.append(f"  gap: {gap}")
        return "\n".join(lines) or "  no outcomes recorded"


def compute_value_realisation(account: dict[str, Any]) -> ValueRealisation:
    criteria = account.get("success_criteria") or []
    investment = float(account.get("arr") or 0) + float(account.get("implementation_cost") or 0)

    outcomes: list[OutcomeResult] = []
    gaps: list[str] = []
    total_value = 0.0

    for c in criteria:
        baseline = _num(c.get("baseline"))
        target = _num(c.get("target"))
        actual = _num(c.get("actual"))
        direction = str(c.get("direction", "increase")).lower()

        attainment = None
        if baseline is not None and target is not None and actual is not None and target != baseline:
            attainment = (actual - baseline) / (target - baseline)
        elif target and actual is not None:
            attainment = (actual / target) if direction == "increase" else (target / actual if actual else None)

        status = c.get("status") or _status_from(attainment)
        value = _num(c.get("monetary_value"))
        if value is None and attainment is not None and c.get("value_per_unit") and actual is not None and baseline is not None:
            value = abs(actual - baseline) * float(c["value_per_unit"])

        if value:
            total_value += value

        outcome = OutcomeResult(
            name=str(c.get("name", "unnamed outcome")),
            metric=str(c.get("metric", "")),
            baseline=baseline, target=target, actual=actual, direction=direction,
            attainment=round(attainment, 3) if attainment is not None else None,
            status=str(status),
            monetary_value=value,
            attribution_note=str(c.get("attribution", "")),
            evidence_source=str(c.get("evidence_source", "")),
        )
        outcomes.append(outcome)

        if baseline is None:
            gaps.append(f"'{outcome.name}' has no baseline, so improvement cannot be proven")
        if not outcome.evidence_source:
            gaps.append(f"'{outcome.name}' has no named evidence source")
        if value and not outcome.attribution_note:
            gaps.append(f"'{outcome.name}' claims monetary value with no attribution argument")

    if not criteria:
        gaps.append("no success criteria defined, value cannot be measured at all")

    roi = round(total_value / investment, 2) if investment and total_value else None
    payback = round(investment / (total_value / 12), 1) if total_value > 0 and investment else None
    evidenced = [o for o in outcomes if o.is_evidenced]
    confidence = "high" if len(evidenced) >= 2 and not gaps else "medium" if evidenced else "low"

    return ValueRealisation(
        account_id=str(account.get("account_id") or account.get("id") or "unknown"),
        outcomes=outcomes, total_value=round(total_value, 2), investment=round(investment, 2),
        roi_ratio=roi, payback_months=payback, evidence_gaps=sorted(set(gaps)), confidence=confidence,
    )


def _status_from(attainment: float | None) -> str:
    if attainment is None:
        return "not_measured"
    if attainment >= 1.0:
        return "met"
    if attainment >= 0.7:
        return "on_track"
    if attainment >= 0.4:
        return "at_risk"
    return "off_track"


def _num(v: Any) -> float | None:
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None
