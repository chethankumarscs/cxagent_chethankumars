"""Customer health scoring.

This is deterministic Python, not model output, for three reasons:
  1. Health scores drive money decisions and must be reproducible and auditable.
  2. The same inputs must produce the same score in January and in July.
  3. A CS leader must be able to explain exactly why an account moved from 72 to 58.

The model's job is to narrate the score and recommend action, never to compute it.

Scoring philosophy: five dimensions, weighted per tenant, each normalised to 0 to 100.
Leading indicators (usage trend, stakeholder coverage) are weighted alongside lagging
ones (CSAT, renewal) deliberately, because a score built only on lagging indicators
tells you about a fire you can no longer put out.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..util.clock import days_between

DEFAULT_WEIGHTS = {
    "product_usage": 0.30,
    "outcome_attainment": 0.20,
    "relationship_strength": 0.20,
    "support_experience": 0.15,
    "commercial_signals": 0.15,
}

BANDS = [(80, "healthy"), (60, "watch"), (40, "at_risk"), (0, "critical")]


@dataclass
class Dimension:
    name: str
    score: float
    weight: float
    drivers: list[str] = field(default_factory=list)
    data_quality: str = "complete"      # complete | partial | missing

    @property
    def contribution(self) -> float:
        return round(self.score * self.weight, 2)


@dataclass
class HealthScore:
    account_id: str
    score: float
    band: str
    dimensions: list[Dimension] = field(default_factory=list)
    trend: float | None = None
    confidence: float = 1.0
    missing_inputs: list[str] = field(default_factory=list)
    computed_at: str = ""

    def explain(self) -> str:
        lines = [f"Health {self.score:.0f} ({self.band})"]
        if self.trend is not None:
            direction = "up" if self.trend > 0 else "down" if self.trend < 0 else "flat"
            lines[0] += f", {direction} {abs(self.trend):.0f} points since last period"
        for d in sorted(self.dimensions, key=lambda x: x.contribution):
            flag = "" if d.data_quality == "complete" else f" [{d.data_quality} data]"
            lines.append(f"  {d.name}: {d.score:.0f} (weight {d.weight:.0%}){flag}")
            for driver in d.drivers[:2]:
                lines.append(f"      {driver}")
        if self.missing_inputs:
            lines.append(f"  Confidence {self.confidence:.0%}, missing: {', '.join(self.missing_inputs)}")
        return "\n".join(lines)

    def to_dict(self) -> dict[str, Any]:
        return {
            "account_id": self.account_id, "score": self.score, "band": self.band,
            "trend": self.trend, "confidence": self.confidence,
            "dimensions": [
                {"name": d.name, "score": d.score, "weight": d.weight,
                 "contribution": d.contribution, "drivers": d.drivers, "data_quality": d.data_quality}
                for d in self.dimensions
            ],
            "missing_inputs": self.missing_inputs,
        }


def compute_health(account: dict[str, Any], weights: dict[str, float] | None = None) -> HealthScore:
    """Compute a health score from a canonical account record.

    Expected shape (all keys optional, missing inputs reduce confidence rather than
    silently scoring zero, which is the mistake that makes scores untrustworthy):

        licensed_seats, active_users_30d, active_users_prev_30d, weekly_active_users,
        feature_adoption (dict name -> bool/float), success_criteria (list of
        {name, target, actual, status}), stakeholders (list of {name, role, level,
        sentiment, last_contact}), tickets (list of {severity, status, created_at,
        resolved_at, csat}), csat, nps, renewal_date, arr, payment_status,
        contract_status, previous_score
    """
    w = _normalise_weights(weights or DEFAULT_WEIGHTS)
    dims = [
        _usage_dimension(account, w.get("product_usage", 0)),
        _outcome_dimension(account, w.get("outcome_attainment", 0)),
        _relationship_dimension(account, w.get("relationship_strength", 0)),
        _support_dimension(account, w.get("support_experience", 0)),
        _commercial_dimension(account, w.get("commercial_signals", 0)),
    ]

    usable = [d for d in dims if d.data_quality != "missing"]
    if usable:
        total_weight = sum(d.weight for d in usable) or 1.0
        score = sum(d.score * d.weight for d in usable) / total_weight
    else:
        score = 50.0

    missing = [d.name for d in dims if d.data_quality == "missing"]
    partial = [d.name for d in dims if d.data_quality == "partial"]
    confidence = round(1.0 - 0.18 * len(missing) - 0.07 * len(partial), 2)

    prev = account.get("previous_score")
    trend = round(score - float(prev), 1) if prev is not None else None

    return HealthScore(
        account_id=str(account.get("account_id") or account.get("id") or "unknown"),
        score=round(score, 1),
        band=_band(score),
        dimensions=dims,
        trend=trend,
        confidence=max(confidence, 0.2),
        missing_inputs=missing,
    )


# --------------------------------------------------------------------- dimensions
def _usage_dimension(a: dict[str, Any], weight: float) -> Dimension:
    seats = _num(a.get("licensed_seats"))
    active = _num(a.get("active_users_30d"))
    prev = _num(a.get("active_users_prev_30d"))
    wau = _num(a.get("weekly_active_users"))
    adoption = a.get("feature_adoption") or {}
    drivers: list[str] = []

    if seats is None or active is None:
        return Dimension("product_usage", 50.0, weight, ["no usage telemetry available"], "missing")

    utilisation = (active / seats) if seats else 0.0
    util_score = min(utilisation / 0.75, 1.0) * 100       # 75% utilisation is full marks
    drivers.append(f"{active:.0f} of {seats:.0f} seats active in 30 days ({utilisation:.0%})")

    if prev and prev > 0:
        change = (active - prev) / prev
        trend_score = max(0.0, min(100.0, 50 + change * 200))
        drivers.append(f"active users {'up' if change >= 0 else 'down'} {abs(change):.0%} month on month")
    else:
        trend_score = util_score

    depth_score = util_score
    if adoption:
        adopted = sum(1 for v in adoption.values() if (v if isinstance(v, (int, float)) else bool(v)))
        depth_score = adopted / len(adoption) * 100
        drivers.append(f"{adopted} of {len(adoption)} key features adopted")

    stickiness_score = depth_score
    if wau and active:
        stickiness = wau / active
        stickiness_score = min(stickiness / 0.6, 1.0) * 100
        drivers.append(f"weekly to monthly active ratio {stickiness:.0%}")

    score = util_score * 0.4 + trend_score * 0.3 + depth_score * 0.2 + stickiness_score * 0.1
    quality = "complete" if (prev and adoption) else "partial"
    return Dimension("product_usage", round(score, 1), weight, drivers, quality)


def _outcome_dimension(a: dict[str, Any], weight: float) -> Dimension:
    criteria = a.get("success_criteria") or []
    if not criteria:
        return Dimension(
            "outcome_attainment", 50.0, weight,
            ["no documented success criteria, which is itself a risk"], "missing",
        )
    met = sum(1 for c in criteria if str(c.get("status", "")).lower() in ("met", "achieved", "green"))
    at_risk = sum(1 for c in criteria if str(c.get("status", "")).lower() in ("at_risk", "amber", "off_track"))
    score = (met / len(criteria)) * 100 - (at_risk / len(criteria)) * 15
    drivers = [f"{met} of {len(criteria)} success criteria met"]
    if at_risk:
        names = ", ".join(str(c.get("name", "unnamed")) for c in criteria if str(c.get("status", "")).lower() in ("at_risk", "amber", "off_track"))
        drivers.append(f"off track: {names}")
    return Dimension("outcome_attainment", round(max(0.0, min(100.0, score)), 1), weight, drivers, "complete")


def _relationship_dimension(a: dict[str, Any], weight: float) -> Dimension:
    people = a.get("stakeholders") or []
    if not people:
        return Dimension("relationship_strength", 40.0, weight, ["no stakeholders mapped"], "missing")

    levels = {str(p.get("level", "")).lower() for p in people}
    if {"executive", "c_level", "sponsor"} & levels:
        exec_cover = 100.0
    elif "vp" in levels:
        exec_cover = 85.0          # divisional leadership is real cover, just not the top
    else:
        exec_cover = 35.0
    breadth = min(len(people) / 5.0, 1.0) * 100

    sentiments = [str(p.get("sentiment", "neutral")).lower() for p in people]
    smap = {"champion": 100, "positive": 80, "neutral": 55, "negative": 20, "detractor": 5}
    sentiment_score = sum(smap.get(s, 55) for s in sentiments) / len(sentiments)

    recency = [days_between(p["last_contact"]) for p in people if p.get("last_contact")]
    if recency:
        freshest = min(recency)
        recency_score = 100 if freshest <= 30 else 70 if freshest <= 60 else 40 if freshest <= 90 else 15
    else:
        recency_score = 50

    drivers = [
        f"{len(people)} stakeholders mapped, executive cover {'present' if exec_cover > 50 else 'missing'}",
        f"{sentiments.count('champion')} champion(s), {sentiments.count('detractor') + sentiments.count('negative')} detractor(s)",
    ]
    if recency:
        drivers.append(f"last contact {min(recency)} days ago")
    if len([p for p in people if str(p.get("sentiment")) == "champion"]) == 1:
        drivers.append("single champion dependency, a key person risk")

    score = exec_cover * 0.35 + breadth * 0.15 + sentiment_score * 0.3 + recency_score * 0.2
    return Dimension("relationship_strength", round(score, 1), weight, drivers, "complete" if recency else "partial")


def _support_dimension(a: dict[str, Any], weight: float) -> Dimension:
    tickets = a.get("tickets") or []
    csat = _num(a.get("csat"))
    if not tickets and csat is None:
        return Dimension("support_experience", 70.0, weight, ["no support data available"], "missing")

    open_sev1 = sum(1 for t in tickets if str(t.get("severity", "")).lower() in ("1", "sev1", "critical") and str(t.get("status", "")).lower() not in ("closed", "resolved"))
    escalations = sum(1 for t in tickets if t.get("escalated"))
    recent = [t for t in tickets if t.get("created_at") and days_between(t["created_at"]) <= 90]
    reopened = sum(1 for t in tickets if _num(t.get("reopen_count")) and _num(t.get("reopen_count")) > 0)

    score = 100.0
    drivers = []
    if open_sev1:
        score -= 35 * min(open_sev1, 2)
        drivers.append(f"{open_sev1} open severity 1 ticket(s)")
    if escalations:
        score -= 10 * min(escalations, 3)
        drivers.append(f"{escalations} escalation(s) on record")
    if len(recent) > 12:
        score -= 15
        drivers.append(f"{len(recent)} tickets in 90 days, above a healthy volume")
    if reopened:
        score -= 8 * min(reopened, 3)
        drivers.append(f"{reopened} ticket(s) reopened, suggesting incomplete resolution")
    if csat is not None:
        csat_score = (csat / 5.0) * 100
        score = score * 0.6 + csat_score * 0.4
        drivers.append(f"support CSAT {csat:.1f} of 5")

    return Dimension("support_experience", round(max(0.0, min(100.0, score)), 1), weight, drivers or ["no negative support signals"], "complete" if (tickets and csat is not None) else "partial")


def _commercial_dimension(a: dict[str, Any], weight: float) -> Dimension:
    drivers = []
    score = 75.0
    quality = "partial"

    renewal = a.get("renewal_date")
    if renewal:
        days = -days_between(renewal)
        quality = "complete"
        if days < 0:
            score -= 40
            drivers.append(f"renewal date passed {abs(days)} days ago without closure")
        elif days <= 90:
            drivers.append(f"renewal in {days} days, inside the decision window")
            if not a.get("renewal_conversation_started"):
                score -= 25
                drivers.append("no renewal conversation recorded yet")
        else:
            drivers.append(f"renewal in {days} days")

    payment = str(a.get("payment_status", "")).lower()
    if payment in ("overdue", "delinquent", "late"):
        score -= 30
        drivers.append(f"payment status is {payment}")
    elif payment == "current":
        score += 5

    if a.get("expansion_in_flight"):
        score += 10
        drivers.append("expansion opportunity in flight")
    if a.get("downgrade_requested"):
        score -= 35
        drivers.append("downgrade requested")
    if str(a.get("contract_status", "")).lower() in ("notice_given", "terminating"):
        score -= 60
        drivers.append("notice of termination received")

    return Dimension("commercial_signals", round(max(0.0, min(100.0, score)), 1), weight, drivers or ["no commercial risk signals"], quality)


# --------------------------------------------------------------------- helpers
def _normalise_weights(weights: dict[str, float]) -> dict[str, float]:
    total = sum(weights.values()) or 1.0
    return {k: v / total for k, v in weights.items()}


def _band(score: float) -> str:
    for threshold, name in BANDS:
        if score >= threshold:
            return name
    return "critical"


def _num(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
