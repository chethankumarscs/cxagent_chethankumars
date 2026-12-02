"""Risk and churn signal detection.

A rules engine, not a model. Each rule encodes a pattern that experienced CS people
recognise, with an explicit severity, a reason, and a recommended play. Rules are
transparent and tunable, which matters because a risk alert nobody trusts is worse
than no alert at all.

Where a statistical churn model exists, it plugs in as one additional signal rather
than replacing this. Rules explain themselves, models do not.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from ..util.clock import days_between
from ..util.log import get_logger

log = get_logger("domain.risk")

SEVERITY_ORDER = {"critical": 4, "high": 3, "medium": 2, "low": 1}


@dataclass
class RiskSignal:
    code: str
    severity: str
    title: str
    evidence: str
    recommended_play: str
    category: str = "general"
    days_to_impact: int | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def rank(self) -> int:
        return SEVERITY_ORDER.get(self.severity, 0)


Rule = Callable[[dict[str, Any]], RiskSignal | None]
_RULES: list[Rule] = []


def rule(fn: Rule) -> Rule:
    _RULES.append(fn)
    return fn


def detect_risks(account: dict[str, Any], health=None) -> list[RiskSignal]:
    """Run every rule against an account record. Ordered by severity then impact."""
    signals: list[RiskSignal] = []
    ctx = dict(account)
    if health is not None:
        ctx["health_score"] = getattr(health, "score", None)
        ctx["health_trend"] = getattr(health, "trend", None)
        ctx["health_band"] = getattr(health, "band", None)
    for r in _RULES:
        try:
            sig = r(ctx)
        except Exception as e:  # noqa: BLE001 - a broken rule must not break detection
            log.warning("risk rule %s raised %s, skipping it", getattr(r, "__name__", "?"), str(e)[:120])
            continue
        if sig:
            signals.append(sig)
    return sorted(signals, key=lambda s: (-s.rank, s.days_to_impact if s.days_to_impact is not None else 999))


# ------------------------------------------------------------------ commercial
@rule
def _notice_given(a: dict[str, Any]) -> RiskSignal | None:
    if str(a.get("contract_status", "")).lower() in ("notice_given", "terminating"):
        return RiskSignal(
            "CHURN_NOTICE", "critical", "Termination notice received",
            "Contract status indicates notice has been served.",
            "Run the churn save play immediately: executive outreach within 24 hours, "
            "root cause review, and a written retention proposal within 5 working days.",
            category="commercial", days_to_impact=0,
        )
    return None


@rule
def _renewal_unworked(a: dict[str, Any]) -> RiskSignal | None:
    renewal = a.get("renewal_date")
    if not renewal:
        return None
    days = -days_between(renewal)
    if 0 <= days <= 120 and not a.get("renewal_conversation_started"):
        sev = "critical" if days <= 45 else "high" if days <= 90 else "medium"
        return RiskSignal(
            "RENEWAL_UNWORKED", sev, f"Renewal in {days} days with no conversation started",
            f"Renewal date is {renewal} and no renewal engagement is recorded.",
            "Open the renewal conversation this week. Confirm the decision maker, the "
            "procurement path and the value evidence before entering the final 30 days.",
            category="commercial", days_to_impact=days,
        )
    return None


@rule
def _payment_overdue(a: dict[str, Any]) -> RiskSignal | None:
    if str(a.get("payment_status", "")).lower() in ("overdue", "delinquent", "late"):
        return RiskSignal(
            "PAYMENT_OVERDUE", "high", "Payment overdue",
            f"Payment status is '{a.get('payment_status')}'.",
            "Coordinate with finance before any commercial conversation. Overdue payment "
            "is often a symptom of an unresolved value or service dispute, so diagnose before chasing.",
            category="commercial",
        )
    return None


@rule
def _downgrade_signal(a: dict[str, Any]) -> RiskSignal | None:
    if a.get("downgrade_requested"):
        return RiskSignal(
            "DOWNGRADE_REQUESTED", "high", "Downgrade requested",
            "A seat or tier reduction has been requested.",
            "Diagnose whether this is budget pressure, consolidation, or unrealised value. "
            "Offer a value review before accepting the reduction, and protect the renewal date.",
            category="commercial",
        )
    return None


# ------------------------------------------------------------------ adoption
@rule
def _usage_decline(a: dict[str, Any]) -> RiskSignal | None:
    cur, prev = a.get("active_users_30d"), a.get("active_users_prev_30d")
    if not cur or not prev or prev <= 0:
        return None
    change = (float(cur) - float(prev)) / float(prev)
    if change <= -0.15:
        sev = "critical" if change <= -0.4 else "high" if change <= -0.25 else "medium"
        return RiskSignal(
            "USAGE_DECLINE", sev, f"Active usage down {abs(change):.0%} month on month",
            f"Active users fell from {prev} to {cur} over the last period.",
            "Segment the decline by team, role and workflow before concluding anything. "
            "Usage drops are usually a workflow change, a staffing change or an unresolved "
            "friction point, not a loss of interest.",
            category="adoption",
        )
    return None


@rule
def _low_utilisation(a: dict[str, Any]) -> RiskSignal | None:
    seats, active = a.get("licensed_seats"), a.get("active_users_30d")
    if not seats or active is None:
        return None
    util = float(active) / float(seats)
    if util < 0.4:
        return RiskSignal(
            "LOW_UTILISATION", "high" if util < 0.25 else "medium",
            f"Only {util:.0%} of licensed seats are active",
            f"{active} of {seats} licensed seats used in the last 30 days.",
            "Unused seats are the single most common source of renewal downgrades. "
            "Run a seat reconciliation and a targeted enablement push now, not at renewal.",
            category="adoption", metadata={"utilisation": round(util, 3)},
        )
    return None


@rule
def _never_onboarded(a: dict[str, Any]) -> RiskSignal | None:
    if a.get("onboarding_status") and str(a["onboarding_status"]).lower() in ("stalled", "incomplete", "not_started"):
        start = a.get("contract_start_date")
        days = days_between(start) if start else None
        if days is None or days > 45:
            return RiskSignal(
                "ONBOARDING_STALLED", "high", "Onboarding incomplete past the expected window",
                f"Onboarding status is '{a['onboarding_status']}'"
                + (f", {days} days after contract start." if days else "."),
                "Escalate internally and run a joint replan with the customer. Time to first "
                "value is the strongest predictor of first year retention.",
                category="onboarding", days_to_impact=0,
            )
    return None


@rule
def _no_outcomes_defined(a: dict[str, Any]) -> RiskSignal | None:
    if not a.get("success_criteria"):
        return RiskSignal(
            "NO_SUCCESS_CRITERIA", "medium", "No documented success criteria",
            "The account has no recorded success criteria or business outcomes.",
            "Without agreed outcomes there is nothing to prove at renewal. Run a value "
            "discovery session and document two or three measurable outcomes with the sponsor.",
            category="value",
        )
    return None


# ------------------------------------------------------------------ relationship
@rule
def _sponsor_missing(a: dict[str, Any]) -> RiskSignal | None:
    people = a.get("stakeholders") or []
    levels = {str(p.get("level", "")).lower() for p in people}
    # A VP counts as executive air cover. Treating only C level as executive produces a
    # false positive on exactly the accounts that are well covered by a divisional leader.
    if people and not ({"executive", "c_level", "sponsor", "vp"} & levels):
        return RiskSignal(
            "NO_EXEC_SPONSOR", "high", "No executive sponsor mapped",
            f"{len(people)} stakeholders are mapped, none at vice president level or above.",
            "Identify and engage an executive sponsor before the next budget cycle. "
            "Accounts without executive air cover lose renewal arguments they should win.",
            category="relationship",
        )
    return None


@rule
def _sponsor_change(a: dict[str, Any]) -> RiskSignal | None:
    if a.get("sponsor_changed_recently"):
        return RiskSignal(
            "SPONSOR_CHANGE", "high", "Executive sponsor has changed",
            "A sponsor change was recorded on this account.",
            "Treat a sponsor change as a reset. Run a re-onboarding of the relationship: "
            "re-establish the business case, the success criteria and the value story within 30 days.",
            category="relationship", days_to_impact=30,
        )
    return None


@rule
def _single_champion(a: dict[str, Any]) -> RiskSignal | None:
    people = a.get("stakeholders") or []
    champions = [p for p in people if str(p.get("sentiment", "")).lower() == "champion"]
    if len(people) >= 2 and len(champions) == 1:
        return RiskSignal(
            "SINGLE_CHAMPION", "medium", "Dependency on a single champion",
            f"Only one of {len(people)} mapped stakeholders is a champion.",
            "Build a second advocate in a different function. Single champion accounts "
            "are one resignation away from becoming cold accounts.",
            category="relationship",
        )
    return None


@rule
def _contact_gone_cold(a: dict[str, Any]) -> RiskSignal | None:
    people = a.get("stakeholders") or []
    dates = [days_between(p["last_contact"]) for p in people if p.get("last_contact")]
    if dates and min(dates) > 60:
        gap = min(dates)
        return RiskSignal(
            "RELATIONSHIP_COLD", "high" if gap > 120 else "medium",
            f"No contact with any stakeholder for {gap} days",
            f"The most recent recorded contact across all stakeholders was {gap} days ago.",
            "Re-engage with a reason to meet, not a check in. Bring a usage insight, a "
            "benchmark or a product update that is relevant to their stated outcome.",
            category="relationship",
        )
    return None


# ------------------------------------------------------------------ support
@rule
def _open_critical(a: dict[str, Any]) -> RiskSignal | None:
    tickets = a.get("tickets") or []
    open_sev1 = [t for t in tickets if str(t.get("severity", "")).lower() in ("1", "sev1", "critical")
                 and str(t.get("status", "")).lower() not in ("closed", "resolved")]
    if open_sev1:
        oldest = max((days_between(t["created_at"]) for t in open_sev1 if t.get("created_at")), default=0)
        return RiskSignal(
            "OPEN_SEV1", "critical", f"{len(open_sev1)} open severity 1 issue(s)",
            f"Oldest open critical issue is {oldest} days old." if oldest else "Critical issues are open.",
            "Run the escalation play. Give the customer a named owner, a communication "
            "cadence and a written recovery plan, even when the fix date is unknown.",
            category="support", days_to_impact=0,
        )
    return None


@rule
def _ticket_volume_spike(a: dict[str, Any]) -> RiskSignal | None:
    tickets = a.get("tickets") or []
    recent = [t for t in tickets if t.get("created_at") and days_between(t["created_at"]) <= 30]
    older = [t for t in tickets if t.get("created_at") and 30 < days_between(t["created_at"]) <= 60]
    if len(recent) >= 5 and len(recent) > 2 * max(len(older), 1):
        return RiskSignal(
            "TICKET_SPIKE", "medium", "Support ticket volume has spiked",
            f"{len(recent)} tickets in the last 30 days against {len(older)} in the prior 30.",
            "Cluster the tickets by theme. A spike is usually one unresolved root cause "
            "presenting as many symptoms, or a change the customer was not prepared for.",
            category="support",
        )
    return None


@rule
def _low_csat(a: dict[str, Any]) -> RiskSignal | None:
    csat = a.get("csat")
    if csat is not None and float(csat) < 3.5:
        return RiskSignal(
            "LOW_CSAT", "high" if float(csat) < 3.0 else "medium", f"CSAT is {float(csat):.1f} of 5",
            f"Recorded satisfaction score is {csat}.",
            "Call the detractors personally. Survey scores tell you something is wrong, "
            "conversations tell you what.",
            category="support",
        )
    return None


# ------------------------------------------------------------------ composite
@rule
def _health_collapse(a: dict[str, Any]) -> RiskSignal | None:
    trend = a.get("health_trend")
    if trend is not None and float(trend) <= -15:
        return RiskSignal(
            "HEALTH_COLLAPSE", "high", f"Health score fell {abs(float(trend)):.0f} points",
            f"Health moved to {a.get('health_score')} ({a.get('health_band')}).",
            "A sharp fall usually has one dominant cause. Identify which dimension moved "
            "most and address that, rather than running a generic recovery plan.",
            category="composite",
        )
    return None


@rule
def _silent_strategic(a: dict[str, Any]) -> RiskSignal | None:
    """The quiet strategic account. High value, no noise, no engagement, no evidence."""
    arr = a.get("arr")
    if not arr or float(arr) < 100000:
        return None
    tickets = a.get("tickets") or []
    people = a.get("stakeholders") or []
    dates = [days_between(p["last_contact"]) for p in people if p.get("last_contact")]
    quiet = (not tickets) and (not dates or min(dates) > 45)
    if quiet and not a.get("success_criteria"):
        return RiskSignal(
            "SILENT_HIGH_VALUE", "high", "High value account with no engagement signal",
            f"ARR {float(arr):,.0f} with no recent tickets, no recent contact and no documented outcomes.",
            "Silence on a strategic account is not health, it is absence of information. "
            "Open a structured business review and rebuild the evidence base before renewal.",
            category="composite",
        )
    return None
