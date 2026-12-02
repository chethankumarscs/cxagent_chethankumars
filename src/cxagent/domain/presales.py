"""Pre-sales qualification and deal scoring. Deterministic, like every other engine here.

The lifecycle does not start at signature. Most retention problems are created before
the contract exists: an unqualified deal, an undocumented success definition, a promise
made in a demo that delivery never heard about. This engine scores the deal while it can
still be fixed.

Scoring follows the qualification dimensions every enterprise sales methodology shares,
expressed as evidence rather than opinion: do we know the metric, the economic buyer, the
decision criteria, the decision process, the pain, the champion, the competition and the
compliance path. Each is present, partial or absent, and absence is the finding.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..util.clock import days_between

DIMENSIONS = {
    "metric": ("Quantified business outcome the buyer will be measured on", 0.16),
    "economic_buyer": ("The person who controls the budget and can sign", 0.16),
    "decision_criteria": ("What they will judge the options against", 0.12),
    "decision_process": ("Steps, approvals and procurement path to signature", 0.12),
    "pain": ("The cost of doing nothing, in their words", 0.14),
    "champion": ("Someone with a personal stake who will spend political capital", 0.14),
    "competition": ("Who or what else is in the frame, including doing nothing", 0.08),
    "compliance": ("Security, legal, regulatory and data residency path", 0.08),
}

STATES = {"evidenced": 1.0, "partial": 0.5, "assumed": 0.25, "unknown": 0.0, "absent": 0.0}
BANDS = [(80, "qualified"), (60, "developing"), (40, "weak"), (0, "unqualified")]


@dataclass
class QualGap:
    dimension: str
    state: str
    question: str
    consequence: str


@dataclass
class DealScore:
    opportunity_id: str
    score: float
    band: str
    win_probability: float
    weighted_value: float
    dimensions: dict[str, str] = field(default_factory=dict)
    gaps: list[QualGap] = field(default_factory=list)
    risks: list[str] = field(default_factory=list)
    next_actions: list[str] = field(default_factory=list)
    downstream_warnings: list[str] = field(default_factory=list)

    def explain(self) -> str:
        lines = [f"Qualification {self.score:.0f} ({self.band}), win probability {self.win_probability:.0%}"]
        for d, s in self.dimensions.items():
            lines.append(f"  {d.replace('_', ' ')}: {s}")
        for g in self.gaps[:4]:
            lines.append(f"  gap: {g.question}")
        for w in self.downstream_warnings:
            lines.append(f"  downstream: {w}")
        return "\n".join(lines)


QUESTIONS = {
    "metric": "What number will improve, from what baseline, by when?",
    "economic_buyer": "Who signs, and have we met them?",
    "decision_criteria": "What will they compare the options against, in their order?",
    "decision_process": "What are the steps between a yes and a signature, and how long does each take?",
    "pain": "What does doing nothing cost them this year?",
    "champion": "Who gains personally if this succeeds, and will they spend capital on it?",
    "competition": "Who else is in the frame, including the status quo?",
    "compliance": "What security, legal or residency review is required and who runs it?",
}

CONSEQUENCES = {
    "metric": "Without a baseline agreed now, value cannot be proven at the first renewal.",
    "economic_buyer": "A deal worked only with a champion is a forecast built on hope.",
    "decision_criteria": "You will be compared on the competitor's criteria instead of your own.",
    "decision_process": "Deals slip at procurement steps nobody mapped in advance.",
    "pain": "A nice to have loses to the budget freeze every time.",
    "champion": "Nobody inside the account will carry this when it gets hard.",
    "competition": "You cannot differentiate against an opponent you have not named.",
    "compliance": "Security review is the single most common cause of a slipped close date.",
}


def score_deal(opp: dict[str, Any]) -> DealScore:
    """Score an opportunity record. Missing dimensions are findings, not zeros to hide."""
    quals = opp.get("qualification") or {}
    value = float(opp.get("value") or 0)

    states, weighted, gaps = {}, 0.0, []
    for dim, (_desc, weight) in DIMENSIONS.items():
        state = str(quals.get(dim, "unknown")).lower()
        if state not in STATES:
            state = "unknown"
        states[dim] = state
        weighted += STATES[state] * weight
        if STATES[state] < 0.75:
            gaps.append(QualGap(dim, state, QUESTIONS[dim], CONSEQUENCES[dim]))

    score = round(weighted * 100, 1)
    band = next(name for threshold, name in BANDS if score >= threshold)

    probability = weighted
    risks, actions, downstream = [], [], []

    close = opp.get("close_date")
    days = -days_between(close) if close else None

    if days is not None and days < 30 and score < 70:
        probability -= 0.2
        risks.append(f"closing in {days} days at {score:.0f} qualification")
        actions.append("Either qualify the open dimensions this week or move the close date honestly")
    if opp.get("competitor"):
        probability -= 0.08
        risks.append(f"competitive: {opp['competitor']}")
    if opp.get("incumbent"):
        probability -= 0.06
        risks.append(f"incumbent in place: {opp['incumbent']}")
    if opp.get("no_decision_risk"):
        probability -= 0.12
        risks.append("status quo is the strongest competitor on this deal")
    if opp.get("security_review_required") and states["compliance"] != "evidenced":
        probability -= 0.1
        risks.append("security review required with no mapped path")
        actions.append("Start the security review now, in parallel, not after commercial agreement")
    if opp.get("poc_requested") and not opp.get("poc_success_criteria"):
        risks.append("POC requested with no agreed success criteria")
        actions.append("Define and sign POC exit criteria before any engineering time is spent")
        downstream.append("A POC without exit criteria becomes an unpaid implementation that never ends")

    # The handover warnings. This is the bridge from pre-sales to delivery.
    if states["metric"] != "evidenced":
        downstream.append("No baseline captured, so the first value review will have nothing to compare against")
    if not opp.get("documented_promises"):
        downstream.append("Verbal commitments made during the cycle are not recorded anywhere delivery can see")
    if states["champion"] in ("unknown", "absent"):
        downstream.append("No champion to carry the implementation through its first difficult week")

    for g in gaps[:3]:
        actions.append(f"Answer before the next meeting: {g.question}")

    probability = max(0.02, min(0.95, probability))
    return DealScore(
        opportunity_id=str(opp.get("opportunity_id") or opp.get("id") or "unknown"),
        score=score, band=band, win_probability=round(probability, 3),
        weighted_value=round(value * probability, 2), dimensions=states, gaps=gaps,
        risks=risks, next_actions=actions, downstream_warnings=downstream,
    )


def discovery_agenda(opp: dict[str, Any]) -> list[dict[str, str]]:
    """Build the next discovery conversation from what is actually missing."""
    scored = score_deal(opp)
    agenda = [{"topic": g.dimension.replace("_", " "), "question": g.question, "why": g.consequence}
              for g in scored.gaps]
    if not agenda:
        agenda.append({"topic": "validation", "question": "What would have to be true for this to fail?",
                       "why": "A fully qualified deal still fails on the risk nobody named."})
    return agenda


def solution_outline(opp: dict[str, Any], account_context: dict[str, Any] | None = None) -> dict[str, Any]:
    """Assemble a solution shape from stated requirements, with the open questions named.

    Deliberately conservative: it lists what the customer said they need, what that
    implies technically, and what is still unknown. It does not invent capability.
    """
    reqs = opp.get("requirements") or []
    integrations = opp.get("integrations") or []
    constraints = opp.get("constraints") or []
    return {
        "opportunity_id": opp.get("opportunity_id"),
        "stated_requirements": reqs,
        "integration_surface": integrations,
        "constraints": constraints,
        "open_questions": [
            q for q in [
                "Peak volume, not average, for each integration point" if integrations else None,
                "Who owns each system on the customer side when it breaks" if integrations else None,
                "Change window length and approval path" if constraints else None,
                "What has failed here before with other vendors",
                "Identity, access and data residency model",
            ] if q
        ],
        "delivery_risks": [
            "Any requirement with no named owner on the customer side is a delivery risk",
            "Any integration without a tested peak volume is a go live risk",
        ],
        "handover_note": "Everything above transfers to delivery verbatim. Nothing agreed verbally "
                         "and left out of this outline will be remembered by the implementation team.",
    }
