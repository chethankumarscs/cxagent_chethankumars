"""Renewal forecasting and expansion signal detection.

Forecasting here is explainable arithmetic over observable signals, not a black box
probability. A CS leader can read the adjustment list and argue with any line of it,
which is exactly what you want in a forecast review.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..util.clock import days_between

CATEGORIES = [(0.85, "commit"), (0.6, "likely"), (0.35, "at_risk"), (0.0, "critical")]


@dataclass
class Adjustment:
    reason: str
    delta: float


@dataclass
class RenewalForecast:
    account_id: str
    arr: float
    renewal_date: str | None
    days_to_renewal: int | None
    probability: float
    category: str
    weighted_arr: float
    adjustments: list[Adjustment] = field(default_factory=list)
    blockers: list[str] = field(default_factory=list)
    required_actions: list[str] = field(default_factory=list)

    def explain(self) -> str:
        lines = [
            f"Renewal {self.category} at {self.probability:.0%} "
            f"({self.arr:,.0f} ARR, weighted {self.weighted_arr:,.0f})"
        ]
        if self.days_to_renewal is not None:
            lines[0] += f", {self.days_to_renewal} days out"
        for adj in sorted(self.adjustments, key=lambda a: a.delta):
            sign = "+" if adj.delta >= 0 else ""
            lines.append(f"  {sign}{adj.delta:.0%}  {adj.reason}")
        for action in self.required_actions:
            lines.append(f"  action: {action}")
        return "\n".join(lines)


def forecast_renewal(account: dict[str, Any], health=None) -> RenewalForecast:
    arr = float(account.get("arr") or 0)
    renewal = account.get("renewal_date")
    days = -days_between(renewal) if renewal else None

    base = 0.75  # an existing customer renews more often than not, and the base is explicit
    adjustments: list[Adjustment] = []
    blockers: list[str] = []
    actions: list[str] = []

    score = getattr(health, "score", None) if health else account.get("health_score")
    if score is not None:
        delta = (float(score) - 65) / 200.0     # 100 gives +0.175, 20 gives -0.225
        adjustments.append(Adjustment(f"health score {float(score):.0f}", round(delta, 3)))

    trend = getattr(health, "trend", None) if health else account.get("health_trend")
    if trend is not None and abs(float(trend)) >= 5:
        adjustments.append(Adjustment(f"health trend {float(trend):+.0f} points", round(float(trend) / 300.0, 3)))

    if account.get("executive_sponsor_engaged"):
        adjustments.append(Adjustment("executive sponsor actively engaged", 0.08))
    else:
        adjustments.append(Adjustment("no engaged executive sponsor", -0.12))
        blockers.append("no engaged executive sponsor")
        actions.append("Secure an executive sponsor meeting before the final 60 days")

    criteria = account.get("success_criteria") or []
    if criteria:
        met = sum(1 for c in criteria if str(c.get("status", "")).lower() in ("met", "achieved", "green"))
        ratio = met / len(criteria)
        adjustments.append(Adjustment(f"{met} of {len(criteria)} outcomes evidenced", round((ratio - 0.5) * 0.3, 3)))
        if ratio < 0.5:
            actions.append("Produce evidence for at least one headline outcome before the renewal conversation")
    else:
        adjustments.append(Adjustment("no documented success criteria", -0.12))
        blockers.append("no documented outcomes to defend the renewal with")
        actions.append("Run value discovery and document measurable outcomes")

    if account.get("champion_departed"):
        adjustments.append(Adjustment("champion has left the organisation", -0.2))
        blockers.append("champion departed")
    if account.get("competitor_evaluation"):
        adjustments.append(Adjustment("competitive evaluation in progress", -0.25))
        blockers.append("active competitive evaluation")
        actions.append("Build a differentiated switching cost and value case within 2 weeks")
    if account.get("budget_pressure"):
        adjustments.append(Adjustment("customer signalled budget pressure", -0.15))
        actions.append("Prepare a scope and commercial flex option before procurement asks")
    if account.get("downgrade_requested"):
        adjustments.append(Adjustment("downgrade requested", -0.18))
    if account.get("multi_year_contract"):
        adjustments.append(Adjustment("multi year agreement in place", 0.1))
    if account.get("expansion_in_flight"):
        adjustments.append(Adjustment("expansion opportunity in flight", 0.07))
    if str(account.get("payment_status", "")).lower() in ("overdue", "delinquent"):
        adjustments.append(Adjustment("payment overdue", -0.1))
    if str(account.get("contract_status", "")).lower() in ("notice_given", "terminating"):
        adjustments.append(Adjustment("termination notice served", -0.6))
        blockers.append("termination notice served")

    if days is not None and days <= 60 and not account.get("renewal_conversation_started"):
        adjustments.append(Adjustment(f"renewal {days} days out and not yet opened", -0.2))
        blockers.append("renewal conversation not started inside 60 days")
        actions.append("Open the renewal conversation this week")

    probability = max(0.02, min(0.98, base + sum(a.delta for a in adjustments)))

    # Some facts are categorical, not incremental. A served termination notice is not a
    # negative weight to be offset by an engaged sponsor and good outcomes: it is a
    # customer who has formally told you they are leaving. Cap rather than sum.
    if str(account.get("contract_status", "")).lower() in ("notice_given", "terminating"):
        probability = min(probability, 0.15)
    return RenewalForecast(
        account_id=str(account.get("account_id") or account.get("id") or "unknown"),
        arr=arr,
        renewal_date=renewal,
        days_to_renewal=days,
        probability=round(probability, 3),
        category=_category(probability),
        weighted_arr=round(arr * probability, 2),
        adjustments=adjustments,
        blockers=blockers,
        required_actions=actions,
    )


def _category(p: float) -> str:
    for threshold, name in CATEGORIES:
        if p >= threshold:
            return name
    return "critical"


@dataclass
class ExpansionSignal:
    code: str
    title: str
    evidence: str
    estimated_value: float | None
    confidence: str
    next_step: str


def find_expansion_signals(account: dict[str, Any]) -> list[ExpansionSignal]:
    """Expansion detection grounded in usage reality, not wishful pipeline building.

    The rule of thumb encoded here: expansion is credible only when the current
    footprint is healthy. Selling more to a customer who is not succeeding with what
    they already have is how churn is manufactured.
    """
    signals: list[ExpansionSignal] = []
    seats = float(account.get("licensed_seats") or 0)
    active = float(account.get("active_users_30d") or 0)
    arr = float(account.get("arr") or 0)
    price_per_seat = (arr / seats) if seats else 0.0
    healthy = float(account.get("health_score") or 0) >= 70 or not account.get("health_score")

    if seats and active / seats > 0.9:
        headroom = max(round(seats * 0.25), 5)
        signals.append(ExpansionSignal(
            "SEAT_SATURATION", "Seat capacity nearly exhausted",
            f"{active:.0f} of {seats:.0f} seats active ({active/seats:.0%}).",
            round(headroom * price_per_seat, 2) if price_per_seat else None,
            "high" if healthy else "medium",
            "Confirm hiring or rollout plans with the sponsor, then propose a seat block "
            "with a volume break rather than waiting for them to hit the ceiling.",
        ))

    adoption = account.get("feature_adoption") or {}
    unadopted = [k for k, v in adoption.items() if not (v if isinstance(v, (int, float)) else bool(v))]
    if unadopted and healthy:
        signals.append(ExpansionSignal(
            "MODULE_WHITESPACE", "Unadopted modules with a healthy base",
            f"Not yet using: {', '.join(unadopted[:4])}.",
            None, "medium",
            "Run a value based demo tied to a stated outcome, not a feature tour. "
            "Only pursue where the current footprint is already delivering.",
        ))

    teams = account.get("departments_using") or []
    potential = account.get("departments_total")
    if teams and potential and len(teams) < int(potential):
        signals.append(ExpansionSignal(
            "DEPARTMENT_WHITESPACE", "Adoption limited to part of the organisation",
            f"{len(teams)} of {potential} departments are using the product.",
            round(arr * (int(potential) - len(teams)) / max(len(teams), 1) * 0.6, 2) if arr else None,
            "medium" if healthy else "low",
            "Use an internal reference from the adopted team to open the next department. "
            "Peer evidence converts far better than vendor claims.",
        ))

    if account.get("usage_above_plan_limit"):
        signals.append(ExpansionSignal(
            "OVERAGE", "Consumption above plan entitlement",
            "Recorded usage exceeds the contracted entitlement.",
            None, "high",
            "Raise this proactively before invoicing. A surprise overage charge costs more "
            "in trust than the revenue is worth.",
        ))

    if account.get("acquisition_or_merger"):
        signals.append(ExpansionSignal(
            "CORPORATE_EVENT", "Acquisition or merger at the customer",
            "A corporate event was recorded on this account.",
            None, "medium",
            "Corporate events cut both ways: they create consolidation opportunity and "
            "consolidation risk. Map the acquiring entity's incumbent vendor quickly.",
        ))

    return signals
