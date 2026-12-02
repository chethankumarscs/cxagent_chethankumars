"""Built in CX tools.

Read tools return real data from the store. Analysis tools call the deterministic
domain engine. Write tools are deliberately split into a draft stage (safe, internal)
and an execute stage (gated), which is what makes `copilot` a genuinely useful level
rather than a euphemism for "does nothing".
"""
from __future__ import annotations

from typing import Any

from ..domain import (
    build_stakeholder_map,
    compute_health,
    compute_value_realisation,
    detect_risks,
    discovery_agenda,
    find_expansion_signals,
    forecast_renewal,
    score_deal,
    solution_outline,
)
from ..governance.injection import wrap_untrusted
from ..util.clock import iso
from .registry import Tool, ToolRegistry, ToolResult

S = {"type": "string"}


def register_builtin(reg: ToolRegistry, ctx) -> None:
    # ------------------------------------------------------------ knowledge
    reg.register(Tool(
        name="search_knowledge",
        description="Search the organisation's ingested knowledge and customer records. "
                    "Returns passages with source attribution for citation.",
        input_schema={"type": "object", "properties": {
            "query": S, "account_id": S, "doc_type": S, "k": {"type": "integer"}},
            "required": ["query"]},
        handler=lambda query, account_id=None, doc_type=None, k=6, **_: _search(ctx, query, account_id, doc_type, k),
        risk="read_internal", scopes=["knowledge:read"], reversible=True, returns_untrusted=True,
        tags=["retrieval"],
    ))

    # ------------------------------------------------------------ pre-sales
    reg.register(Tool(
        name="score_opportunity",
        description="Score an open opportunity across the eight qualification dimensions, with the "
                    "gaps, the win probability and the downstream delivery warnings.",
        input_schema={"type": "object", "properties": {"opportunity_id": S}, "required": ["opportunity_id"]},
        handler=lambda opportunity_id, **_: _score_opp(ctx, opportunity_id),
        risk="read_internal", scopes=["account:read"], reversible=True, tags=["presales"],
    ))

    reg.register(Tool(
        name="build_discovery_agenda",
        description="Build the next discovery conversation from what is actually unknown on the deal, "
                    "with the consequence of each gap.",
        input_schema={"type": "object", "properties": {"opportunity_id": S}, "required": ["opportunity_id"]},
        handler=lambda opportunity_id, **_: _agenda(ctx, opportunity_id),
        risk="read_internal", scopes=["account:read"], reversible=True, tags=["presales"],
    ))

    reg.register(Tool(
        name="design_solution_outline",
        description="Assemble a solution shape from stated requirements and integrations, naming the "
                    "open questions and delivery risks rather than inventing capability.",
        input_schema={"type": "object", "properties": {"opportunity_id": S}, "required": ["opportunity_id"]},
        handler=lambda opportunity_id, **_: _solution(ctx, opportunity_id),
        risk="write_internal_draft", scopes=["draft:create"], reversible=True, tags=["presales", "technical"],
    ))

    reg.register(Tool(
        name="list_opportunities",
        description="List open opportunities with qualification band, value and close date.",
        input_schema={"type": "object", "properties": {"stage": S, "band": S}},
        handler=lambda **kw: _list_opps(ctx, **kw),
        risk="read_internal", scopes=["account:read"], reversible=True, tags=["presales"],
    ))

    reg.register(Tool(
        name="prepare_handover",
        description="Produce the sales to delivery handover pack: qualification evidence, promises made, "
                    "baselines captured and the gaps delivery will inherit.",
        input_schema={"type": "object", "properties": {"opportunity_id": S}, "required": ["opportunity_id"]},
        handler=lambda opportunity_id, **_: _handover(ctx, opportunity_id),
        risk="write_internal_draft", scopes=["report:create"], reversible=True, tags=["presales", "lifecycle"],
    ))

    # ------------------------------------------------------------ account
    reg.register(Tool(
        name="get_account",
        description="Fetch the full canonical record for one customer account: commercial terms, "
                    "usage, stakeholders, tickets, success criteria and lifecycle stage.",
        input_schema={"type": "object", "properties": {"account_id": S}, "required": ["account_id"]},
        handler=lambda account_id, **_: _get_account(ctx, account_id),
        risk="read_internal", scopes=["account:read"], reversible=True, tags=["account"],
    ))

    reg.register(Tool(
        name="list_accounts",
        description="List accounts in the portfolio with optional filters on segment, health band, "
                    "lifecycle stage or renewal window in days.",
        input_schema={"type": "object", "properties": {
            "segment": S, "band": S, "stage": S, "renewal_within_days": {"type": "integer"}}},
        handler=lambda **kw: _list_accounts(ctx, **kw),
        risk="read_internal", scopes=["account:read"], reversible=True, tags=["portfolio"],
    ))

    # ------------------------------------------------------------ analysis
    reg.register(Tool(
        name="compute_health_score",
        description="Compute the deterministic health score for an account with a full explanation "
                    "of every dimension and driver. Reproducible and auditable.",
        input_schema={"type": "object", "properties": {"account_id": S}, "required": ["account_id"]},
        handler=lambda account_id, **_: _health(ctx, account_id),
        risk="read_internal", scopes=["health:read"], reversible=True, tags=["analysis"],
    ))

    reg.register(Tool(
        name="detect_risk_signals",
        description="Run the risk rules engine over an account and return ranked signals, each with "
                    "evidence and a recommended play.",
        input_schema={"type": "object", "properties": {"account_id": S}, "required": ["account_id"]},
        handler=lambda account_id, **_: _risks(ctx, account_id),
        risk="read_internal", scopes=["health:read"], reversible=True, tags=["analysis"],
    ))

    reg.register(Tool(
        name="forecast_renewal",
        description="Produce an explainable renewal probability with the adjustment list, blockers "
                    "and required actions.",
        input_schema={"type": "object", "properties": {"account_id": S}, "required": ["account_id"]},
        handler=lambda account_id, **_: _renewal(ctx, account_id),
        risk="read_internal", scopes=["commercial:read"], reversible=True, tags=["commercial"],
    ))

    reg.register(Tool(
        name="find_expansion_opportunities",
        description="Detect credible expansion signals for an account, grounded in usage and health "
                    "rather than wishful pipeline building.",
        input_schema={"type": "object", "properties": {"account_id": S}, "required": ["account_id"]},
        handler=lambda account_id, **_: _expansion(ctx, account_id),
        risk="read_internal", scopes=["commercial:read"], reversible=True, tags=["commercial"],
    ))

    reg.register(Tool(
        name="map_stakeholders",
        description="Build the influence and sentiment map for an account, with coverage gaps and "
                    "specific relationship plays.",
        input_schema={"type": "object", "properties": {"account_id": S}, "required": ["account_id"]},
        handler=lambda account_id, **_: _stakeholders(ctx, account_id),
        risk="read_internal", scopes=["account:read"], reversible=True, tags=["relationship"],
    ))

    reg.register(Tool(
        name="measure_value_realisation",
        description="Measure outcome attainment and ROI against documented success criteria, and "
                    "name the evidence gaps that would not survive a CFO review.",
        input_schema={"type": "object", "properties": {"account_id": S}, "required": ["account_id"]},
        handler=lambda account_id, **_: _value(ctx, account_id),
        risk="read_internal", scopes=["account:read"], reversible=True, tags=["value"],
    ))

    reg.register(Tool(
        name="portfolio_triage",
        description="Rank the whole portfolio by what needs attention today, combining health, risk "
                    "severity, revenue at stake and time to impact.",
        input_schema={"type": "object", "properties": {"limit": {"type": "integer"}}},
        handler=lambda limit=10, **_: _triage(ctx, limit),
        risk="read_internal", scopes=["account:read"], reversible=True, tags=["portfolio"],
    ))

    # ------------------------------------------------------------ memory
    reg.register(Tool(
        name="recall_account_history",
        description="Retrieve the interaction timeline and durable facts for an account, including "
                    "superseded facts so changes over time are visible.",
        input_schema={"type": "object", "properties": {"account_id": S, "limit": {"type": "integer"}},
                      "required": ["account_id"]},
        handler=lambda account_id, limit=20, **_: _recall(ctx, account_id, limit),
        risk="read_internal", scopes=["account:read"], reversible=True, tags=["memory"],
    ))

    reg.register(Tool(
        name="propose_fact",
        description="Propose a durable fact about an account for human review. Facts never enter "
                    "long term memory without approval.",
        input_schema={"type": "object", "properties": {"account_id": S, "subject": S, "content": S},
                      "required": ["account_id", "subject", "content"]},
        handler=lambda account_id, subject, content, **_: _propose(ctx, account_id, subject, content),
        risk="write_internal_draft", scopes=["knowledge:write"], reversible=True, tags=["memory"],
    ))

    # ------------------------------------------------------------ drafting
    reg.register(Tool(
        name="draft_email",
        description="Draft a customer email. Produces a draft for human review and never sends it.",
        input_schema={"type": "object", "properties": {
            "account_id": S, "to": S, "purpose": S, "key_points": {"type": "array", "items": S},
            "tone": S}, "required": ["account_id", "purpose"]},
        handler=lambda **kw: _draft(ctx, "email", kw),
        risk="write_internal_draft", scopes=["draft:create"], reversible=True, supports_dry_run=True,
        tags=["communication"],
    ))

    reg.register(Tool(
        name="build_qbr",
        description="Assemble a quarterly business review pack from the account's real data: value "
                    "evidence, adoption, support, risks, roadmap asks and the commercial position.",
        input_schema={"type": "object", "properties": {"account_id": S, "audience": S},
                      "required": ["account_id"]},
        handler=lambda account_id, audience="executive", **_: _qbr(ctx, account_id, audience),
        risk="write_internal_draft", scopes=["report:create"], reversible=True, tags=["executive"],
    ))

    reg.register(Tool(
        name="create_action_plan",
        description="Create a dated action plan with owners from a set of risks or objectives.",
        input_schema={"type": "object", "properties": {
            "account_id": S, "objective": S, "horizon_days": {"type": "integer"}},
            "required": ["account_id", "objective"]},
        handler=lambda **kw: _draft(ctx, "action_plan", kw),
        risk="write_internal_draft", scopes=["draft:create"], reversible=True, tags=["planning"],
    ))

    # ------------------------------------------------------------ gated writes
    reg.register(Tool(
        name="send_email",
        description="Send an email that has already been drafted and approved. Customer visible and "
                    "irreversible, so it always requires explicit approval.",
        input_schema={"type": "object", "properties": {"draft_id": S}, "required": ["draft_id"]},
        handler=lambda draft_id, **_: _send_email(ctx, draft_id),
        risk="external_communication", scopes=["draft:create"], reversible=False, idempotent=False,
        tags=["communication"],
    ))

    reg.register(Tool(
        name="request_commercial_concession",
        description="Raise a request for a discount, credit or commercial flex. Always requires two "
                    "distinct approvers and never executes on its own.",
        input_schema={"type": "object", "properties": {
            "account_id": S, "kind": S, "amount": {"type": "number"}, "rationale": S,
            "revenue_at_risk": {"type": "number"}}, "required": ["account_id", "kind", "rationale"]},
        handler=lambda **kw: _concession(ctx, kw),
        risk="commercial", scopes=["commercial:propose"], reversible=False, idempotent=False,
        tags=["commercial"],
    ))

    reg.register(Tool(
        name="update_crm_note",
        description="Write a note to the CRM record for an account.",
        input_schema={"type": "object", "properties": {"account_id": S, "note": S},
                      "required": ["account_id", "note"]},
        handler=lambda account_id, note, **_: _crm_note(ctx, account_id, note),
        risk="write_internal_system", scopes=["account:annotate"], reversible=True, tags=["crm"],
    ))


# ===================================================================== handlers
def _search(ctx, query: str, account_id: str | None, doc_type: str | None, k: int) -> ToolResult:
    filters = {"doc_type": doc_type} if doc_type else None
    res = ctx.retriever.retrieve(query, tenant_id=ctx.tenant_id, account_id=account_id, filters=filters, k=k)
    if res.is_empty:
        return ToolResult(True, {"passages": [], "note": "no evidence found for this query"}, source="knowledge")
    return ToolResult(
        True,
        {
            "context": wrap_untrusted(res.as_context(), source="knowledge_base", retrieved_at=res.retrieved_at),
            "references": res.reference_map(),
            "conflicts": [c.describe() for c in _conflicts(res)],
        },
        untrusted=True, source="knowledge",
    )


def _conflicts(res):
    from ..rag.conflicts import detect_conflicts

    return detect_conflicts(res.chunks)


def _opp(ctx, opportunity_id: str) -> dict[str, Any] | None:
    for o in ctx.opportunities:
        if o.get("opportunity_id") == opportunity_id:
            return o
    return None


def _score_opp(ctx, opportunity_id: str) -> ToolResult:
    o = _opp(ctx, opportunity_id)
    if not o:
        return ToolResult(False, error=f"no opportunity '{opportunity_id}'")
    s = score_deal(o)
    return ToolResult(True, {
        "opportunity_id": s.opportunity_id, "score": s.score, "band": s.band,
        "win_probability": s.win_probability, "weighted_value": s.weighted_value,
        "dimensions": s.dimensions, "risks": s.risks, "next_actions": s.next_actions,
        "downstream_warnings": s.downstream_warnings,
        "gaps": [{"dimension": g.dimension, "state": g.state, "question": g.question,
                  "consequence": g.consequence} for g in s.gaps],
        "explanation": s.explain(),
    }, source="presales_engine")


def _agenda(ctx, opportunity_id: str) -> ToolResult:
    o = _opp(ctx, opportunity_id)
    if not o:
        return ToolResult(False, error=f"no opportunity '{opportunity_id}'")
    return ToolResult(True, {"agenda": discovery_agenda(o)}, source="presales_engine")


def _solution(ctx, opportunity_id: str) -> ToolResult:
    o = _opp(ctx, opportunity_id)
    if not o:
        return ToolResult(False, error=f"no opportunity '{opportunity_id}'")
    outline = solution_outline(o)
    return ToolResult(True, {"draft_id": ctx.drafts.create("solution_outline", outline),
                             "outline": outline}, source="solution_engine")


def _list_opps(ctx, stage=None, band=None, **_) -> ToolResult:
    out = []
    for o in ctx.opportunities:
        s = score_deal(o)
        if stage and o.get("stage") != stage:
            continue
        if band and s.band != band:
            continue
        out.append({"opportunity_id": o.get("opportunity_id"), "name": o.get("name"),
                    "account": o.get("account_name"), "industry": o.get("industry"),
                    "value": o.get("value"), "stage": o.get("stage"), "close_date": o.get("close_date"),
                    "qualification": s.score, "band": s.band, "win_probability": s.win_probability})
    out.sort(key=lambda r: r["value"] or 0, reverse=True)
    return ToolResult(True, {"opportunities": out, "count": len(out)}, source="opportunity_store")


def _handover(ctx, opportunity_id: str) -> ToolResult:
    """The six question handover check from knowledge/domains/02-lifecycle-and-journey.md."""
    o = _opp(ctx, opportunity_id)
    if not o:
        return ToolResult(False, error=f"no opportunity '{opportunity_id}'")
    s = score_deal(o)
    answers = {
        "why_did_they_buy": o.get("business_problem") or None,
        "who_signed_championed_objected": o.get("buying_committee") or None,
        "what_was_promised": o.get("documented_promises") or None,
        "what_did_we_win_against": o.get("competitor") or None,
        "implicit_success_definition": o.get("implicit_success") or None,
        "commercial_structure": o.get("commercial_structure") or None,
    }
    unanswered = [k for k, v in answers.items() if not v]
    pack = {
        "opportunity_id": opportunity_id, "account": o.get("account_name"),
        "qualification_at_close": {"score": s.score, "band": s.band},
        "six_questions": answers, "unanswered": unanswered,
        "baselines_captured": o.get("baselines") or [],
        "inherited_risks": s.downstream_warnings,
        "verdict": "complete" if not unanswered else "incomplete",
        "rule": "A handover with open questions is not complete. Each one is a risk item with an "
                "owner, not an inconvenience for delivery to work around.",
    }
    return ToolResult(True, {"draft_id": ctx.drafts.create("handover", pack), "pack": pack},
                      source="lifecycle_engine")


def _get_account(ctx, account_id: str) -> ToolResult:
    acct = ctx.accounts.get(account_id)
    if not acct:
        return ToolResult(False, error=f"no account '{account_id}' in this tenant")
    return ToolResult(True, acct, source="account_store")


def _list_accounts(ctx, segment=None, band=None, stage=None, renewal_within_days=None, **_) -> ToolResult:
    from ..util.clock import days_between

    out = []
    for acct in ctx.accounts.all():
        if segment and acct.get("segment") != segment:
            continue
        if stage and acct.get("lifecycle_stage") != stage:
            continue
        if band:
            if compute_health(acct, ctx.health_weights).band != band:
                continue
        if renewal_within_days and acct.get("renewal_date"):
            if -days_between(acct["renewal_date"]) > int(renewal_within_days):
                continue
        out.append({k: acct.get(k) for k in ("account_id", "name", "segment", "arr", "renewal_date", "lifecycle_stage")})
    return ToolResult(True, {"accounts": out, "count": len(out)}, source="account_store")


def _health(ctx, account_id: str) -> ToolResult:
    acct = ctx.accounts.get(account_id)
    if not acct:
        return ToolResult(False, error=f"no account '{account_id}'")
    h = compute_health(acct, ctx.health_weights)
    return ToolResult(True, {**h.to_dict(), "explanation": h.explain()}, source="health_engine")


def _risks(ctx, account_id: str) -> ToolResult:
    acct = ctx.accounts.get(account_id)
    if not acct:
        return ToolResult(False, error=f"no account '{account_id}'")
    h = compute_health(acct, ctx.health_weights)
    signals = detect_risks({**acct, "health_score": h.score, "health_trend": h.trend, "health_band": h.band}, h)
    return ToolResult(True, {"signals": [s.__dict__ for s in signals], "count": len(signals)}, source="risk_engine")


def _renewal(ctx, account_id: str) -> ToolResult:
    acct = ctx.accounts.get(account_id)
    if not acct:
        return ToolResult(False, error=f"no account '{account_id}'")
    h = compute_health(acct, ctx.health_weights)
    f = forecast_renewal(acct, h)
    return ToolResult(True, {
        "probability": f.probability, "category": f.category, "weighted_arr": f.weighted_arr,
        "days_to_renewal": f.days_to_renewal, "blockers": f.blockers,
        "required_actions": f.required_actions,
        "adjustments": [{"reason": a.reason, "delta": a.delta} for a in f.adjustments],
        "explanation": f.explain(),
    }, source="renewal_engine")


def _expansion(ctx, account_id: str) -> ToolResult:
    acct = ctx.accounts.get(account_id)
    if not acct:
        return ToolResult(False, error=f"no account '{account_id}'")
    h = compute_health(acct, ctx.health_weights)
    sigs = find_expansion_signals({**acct, "health_score": h.score})
    return ToolResult(True, {"signals": [s.__dict__ for s in sigs]}, source="expansion_engine")


def _stakeholders(ctx, account_id: str) -> ToolResult:
    acct = ctx.accounts.get(account_id)
    if not acct:
        return ToolResult(False, error=f"no account '{account_id}'")
    m = build_stakeholder_map(acct)
    return ToolResult(True, {
        "coverage_score": m.coverage_score, "gaps": m.gaps, "plays": m.plays,
        "quadrants": {q: [p.name for p in people] for q, people in m.by_quadrant().items()},
        "rendered": m.render(),
    }, source="stakeholder_engine")


def _value(ctx, account_id: str) -> ToolResult:
    acct = ctx.accounts.get(account_id)
    if not acct:
        return ToolResult(False, error=f"no account '{account_id}'")
    v = compute_value_realisation(acct)
    return ToolResult(True, {
        "total_value": v.total_value, "investment": v.investment, "roi_ratio": v.roi_ratio,
        "payback_months": v.payback_months, "confidence": v.confidence,
        "evidence_gaps": v.evidence_gaps,
        "outcomes": [o.__dict__ for o in v.outcomes], "summary": v.summary(),
    }, source="value_engine")


def _triage(ctx, limit: int) -> ToolResult:
    rows = []
    for acct in ctx.accounts.all():
        h = compute_health(acct, ctx.health_weights)
        enriched = {**acct, "health_score": h.score, "health_trend": h.trend, "health_band": h.band}
        signals = detect_risks(enriched, h)
        f = forecast_renewal(acct, h)
        top = signals[0] if signals else None
        urgency = (
            (signals[0].rank * 25 if signals else 0)
            + (100 - h.score) * 0.5
            + (30 if f.category in ("at_risk", "critical") else 0)
            + min(float(acct.get("arr") or 0) / 10000, 30)
        )
        rows.append({
            "account_id": acct.get("account_id"), "name": acct.get("name"),
            "health": h.score, "band": h.band, "trend": h.trend,
            "arr": acct.get("arr"), "renewal_category": f.category,
            "arr_at_risk": round(float(acct.get("arr") or 0) * (1 - f.probability), 0),
            "top_signal": top.title if top else None,
            "top_signal_severity": top.severity if top else None,
            "recommended_play": top.recommended_play if top else "No action required this week",
            "urgency": round(urgency, 1),
        })
    rows.sort(key=lambda r: r["urgency"], reverse=True)
    return ToolResult(True, {"accounts": rows[:limit], "total_reviewed": len(rows)}, source="triage_engine")


def _recall(ctx, account_id: str, limit: int) -> ToolResult:
    from ..memory import MemoryKind

    timeline = ctx.memory.timeline(account_id, limit=limit)
    facts = ctx.memory.recall(kinds=[MemoryKind.SEMANTIC], account_id=account_id, limit=limit)
    return ToolResult(True, {
        "timeline": [{"when": r.created_at, "what": r.content, "subject": r.subject} for r in timeline],
        "facts": [{"subject": r.subject, "fact": r.content, "since": r.valid_from,
                   "confidence": r.confidence.value} for r in facts],
    }, source="memory")


def _propose(ctx, account_id: str, subject: str, content: str) -> ToolResult:
    cid = ctx.memory.propose_fact(content, account_id=account_id, subject=subject)
    return ToolResult(True, {"candidate_id": cid, "status": "pending_review"}, source="memory")


def _draft(ctx, kind: str, payload: dict[str, Any]) -> ToolResult:
    draft_id = ctx.drafts.create(kind, payload)
    return ToolResult(True, {
        "draft_id": draft_id, "kind": kind, "status": "awaiting_human_review",
        "note": "Drafts are never sent automatically. Review, edit, then request approval to send.",
        "payload": payload,
    }, source="draft_store")


def _qbr(ctx, account_id: str, audience: str) -> ToolResult:
    acct = ctx.accounts.get(account_id)
    if not acct:
        return ToolResult(False, error=f"no account '{account_id}'")
    h = compute_health(acct, ctx.health_weights)
    v = compute_value_realisation(acct)
    f = forecast_renewal(acct, h)
    sm = build_stakeholder_map(acct)
    risks = detect_risks({**acct, "health_score": h.score, "health_trend": h.trend}, h)
    pack = {
        "account": acct.get("name"), "audience": audience, "generated_at": iso(),
        "executive_summary_inputs": {
            "health": h.to_dict(), "value": {"roi_ratio": v.roi_ratio, "confidence": v.confidence,
                                             "outcomes": [o.__dict__ for o in v.outcomes]},
            "commercial": {"category": f.category, "probability": f.probability,
                           "days_to_renewal": f.days_to_renewal},
        },
        "adoption": {"seats": acct.get("licensed_seats"), "active": acct.get("active_users_30d"),
                     "features": acct.get("feature_adoption")},
        "support": {"open_tickets": len([t for t in (acct.get("tickets") or [])
                                         if str(t.get("status")).lower() not in ("closed", "resolved")]),
                    "csat": acct.get("csat")},
        "risks": [{"title": r.title, "severity": r.severity, "play": r.recommended_play} for r in risks[:5]],
        "relationship": {"coverage": sm.coverage_score, "gaps": sm.gaps},
        "evidence_gaps": v.evidence_gaps,
        "asks": f.required_actions,
    }
    draft_id = ctx.drafts.create("qbr", pack)
    return ToolResult(True, {"draft_id": draft_id, "pack": pack}, source="qbr_builder")


def _send_email(ctx, draft_id: str) -> ToolResult:
    """Approval binding is enforced by ToolRunner before this is ever reached.

    Having the tool re-verify as well meant two components owned the same rule and
    disagreed about the payload shape, which silently blocked approved sends. One owner.
    """
    draft = ctx.drafts.get(draft_id)
    if not draft:
        return ToolResult(False, error=f"no draft '{draft_id}'")
    connector = ctx.connectors.get("email")
    if not connector:
        return ToolResult(False, error="no email connector is configured. Configure one in config/integrations.yaml.")
    return ToolResult(True, connector.send(draft["payload"]), source="email_connector")


def _concession(ctx, payload: dict[str, Any]) -> ToolResult:
    """A concession is drafted with its full commercial justification, never applied here.

    The four facts the agent must be able to state before any discount, per the
    commercial decision rule in knowledge/domains/01-b2b-saas-economics.md.
    """
    acct = ctx.accounts.get(payload.get("account_id")) or {}
    arr = float(acct.get("arr") or 0)
    amount = float(payload.get("amount") or 0)
    case = {
        "account": acct.get("name"),
        "kind": payload.get("kind"),
        "amount": amount,
        "share_of_arr": round(amount / arr, 4) if arr else None,
        "revenue_at_risk": payload.get("revenue_at_risk"),
        "rationale": payload.get("rationale"),
        "precedent_warning": "A concession given without a trade resets the baseline for every "
                             "future conversation on this account and its segment peers.",
        "non_commercial_alternative_required": True,
    }
    return ToolResult(True, {"concession_request": case, "status": "awaiting_dual_control"}, source="commercial")


def _crm_note(ctx, account_id: str, note: str) -> ToolResult:
    connector = ctx.connectors.get("crm")
    if not connector:
        return ToolResult(False, error="no CRM connector is configured")
    return ToolResult(True, connector.write_note(account_id, note), source="crm")
