"""The orchestrator. Turns a human request into evidence, analysis and a recommendation.

Flow:
    1. Resolve the account the request is about, if any.
    2. Plan (playbook when one matches, model or heuristic otherwise).
    3. Execute each step through the governed runner.
    4. Assemble evidence, including deterministic analysis output.
    5. Ask the model to synthesise, with the agent contract as the system prompt.
    6. Verify citations and surface gaps, conflicts and approvals.

If no model is available, the orchestrator still returns real analysis from the
deterministic engines, clearly labelled. That is a design decision: the valuable part
of a CX agent is the structured judgement, and the model is the narrator.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..execution.planner import Plan, Planner
from ..execution.runner import ToolRunner
from ..models.base import Message
from ..rag.citations import CitationBuilder
from ..util.clock import iso
from ..util.log import get_logger
from ..util.yamlio import load

log = get_logger("agents.orchestrator")

REPO_ROOT = Path(__file__).resolve().parents[3]

SYSTEM_SUFFIX = """
# Runtime context

Agent name: {agent_name}
Operating level: {level}
Tenant: {tenant} ({region}, {timezone})
User role: {user_role}
Today: {today}

# Evidence handling

Evidence passages are labelled [E1], [E2] and so on. Cite them inline for every
material claim. Never cite a label that does not appear in the evidence. Deterministic
analysis blocks (health, risk, renewal, value, stakeholders) are computed by code and
are authoritative: use their numbers exactly, never recalculate or round them away.

If evidence is missing for something the answer needs, say so under "Gaps".
"""


@dataclass
class AgentAnswer:
    text: str
    plan: Plan | None = None
    evidence_refs: dict[str, Any] = field(default_factory=dict)
    analysis: dict[str, Any] = field(default_factory=dict)
    conflicts: list[str] = field(default_factory=list)
    citation_coverage: float = 1.0
    uncited_claims: list[str] = field(default_factory=list)
    invalid_refs: list[str] = field(default_factory=list)
    pending_approvals: list[str] = field(default_factory=list)
    model_used: str = ""
    cost_usd: float = 0.0
    offline: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "answer": self.text, "analysis": self.analysis, "conflicts": self.conflicts,
            "citation_coverage": self.citation_coverage, "uncited_claims": self.uncited_claims,
            "invalid_refs": self.invalid_refs, "pending_approvals": self.pending_approvals,
            "model": self.model_used, "cost_usd": self.cost_usd, "offline": self.offline,
            "plan": [{"tool": s.tool, "arguments": s.arguments, "why": s.why} for s in (self.plan.steps if self.plan else [])],
        }


class Orchestrator:
    def __init__(self, runtime, principal=None):
        self.rt = runtime
        self.runner = ToolRunner(runtime, principal)
        self.planner = Planner(runtime)
        self._contract = _read(REPO_ROOT / "AGENTS.md")

    # ------------------------------------------------------------------ public
    def ask(self, question: str, *, account_id: str | None = None, session_id: str = "default") -> AgentAnswer:
        account_id = account_id or self._resolve_account(question)
        plan = self.planner.heuristic(question, account_id) if self._prefer_heuristic() \
            else self.planner.from_goal(question, account_id=account_id)
        return self._execute_and_answer(question, plan, account_id, session_id)

    def run_playbook(self, playbook_id: str, *, account_id: str | None = None, session_id: str = "default") -> AgentAnswer:
        path = REPO_ROOT / "playbooks" / f"{playbook_id}.yaml"
        if not path.exists():
            raise FileNotFoundError(f"no playbook '{playbook_id}' in playbooks/")
        pb = load(path)
        plan = self.planner.from_playbook(pb, account_id=account_id)
        goal = pb.get("objective", pb.get("name", playbook_id))
        return self._execute_and_answer(goal, plan, account_id, session_id, playbook=pb)

    def daily_briefing(self) -> AgentAnswer:
        plan = Plan(goal="daily briefing", source="builtin", steps=[])
        triage = self.runner.run("portfolio_triage", {"limit": 8})
        rows = (triage.result.data or {}).get("accounts", []) if triage.result else []

        lines = [f"Portfolio briefing, {iso()[:10]}", ""]
        attention = [r for r in rows if r["top_signal_severity"] in ("critical", "high")]
        at_risk_arr = sum(r["arr_at_risk"] or 0 for r in rows)

        lines.append(f"{len(attention)} of {len(rows)} reviewed accounts need attention. "
                     f"Approximately {at_risk_arr:,.0f} of ARR is unprotected on current signals.")
        lines.append("")
        for r in rows[:6]:
            if not r["top_signal"]:
                continue
            lines.append(f"  {r['name'] or r['account_id']} | health {r['health']:.0f} ({r['band']}) "
                         f"| {r['renewal_category']} | {r['top_signal']}")
            lines.append(f"      {r['recommended_play'][:150]}")
        pending = self.rt.approvals.pending(self.rt.tenant_id)
        if pending:
            lines.append("")
            lines.append(f"{len(pending)} action(s) waiting on your approval.")

        return AgentAnswer(
            text="\n".join(lines), plan=plan,
            analysis={"triage": rows, "arr_at_risk": at_risk_arr},
            pending_approvals=[p.id for p in pending],
            offline=True,
        )

    # ------------------------------------------------------------------ internals
    def _execute_and_answer(
        self, question: str, plan: Plan, account_id: str | None, session_id: str,
        playbook: dict[str, Any] | None = None,
    ) -> AgentAnswer:
        evidence_blocks: list[str] = []
        analysis: dict[str, Any] = {}
        refs: dict[str, Any] = {}
        conflicts: list[str] = []
        pending: list[str] = []

        for step in plan.steps:
            record = self.runner.run(step.tool, step.arguments, account_id=account_id)
            if record.verdict == "needs_approval" and record.approval_id:
                pending.append(record.approval_id)
                continue
            if not record.ok or record.result is None:
                if record.error:
                    evidence_blocks.append(f"[step {step.tool} unavailable: {record.error}]")
                continue

            data = record.result.data
            if step.tool == "search_knowledge" and isinstance(data, dict):
                if data.get("context"):
                    evidence_blocks.append(data["context"])
                refs.update(data.get("references") or {})
                conflicts.extend(data.get("conflicts") or [])
            else:
                analysis[step.tool] = data
                evidence_blocks.append(f"## Deterministic analysis: {step.tool}\n{_render(data)}")

        self.rt.memory.record_episode(
            f"Question handled: {question[:200]}", account_id=account_id,
            subject="agent_interaction", source="orchestrator",
        )

        answer_text, model_used, cost, offline = self._synthesise(
            question, evidence_blocks, account_id, playbook,
        )

        report = CitationBuilder(refs).verify(answer_text) if refs else None
        return AgentAnswer(
            text=answer_text, plan=plan, evidence_refs=refs, analysis=analysis,
            conflicts=sorted(set(conflicts)),
            citation_coverage=report.coverage if report else 1.0,
            uncited_claims=report.uncited_claims if report else [],
            invalid_refs=report.invalid_refs if report else [],
            pending_approvals=pending, model_used=model_used, cost_usd=cost, offline=offline,
        )

    def _synthesise(
        self, question: str, evidence: list[str], account_id: str | None, playbook: dict[str, Any] | None
    ) -> tuple[str, str, float, bool]:
        system = self._contract + SYSTEM_SUFFIX.format(
            agent_name=self.rt.settings.agent_name,
            level=self.rt.settings.autonomy_level,
            tenant=self.rt.settings.agent.get("tenant", {}).get("name", self.rt.tenant_id),
            region=self.rt.settings.agent.get("tenant", {}).get("region", "unspecified"),
            timezone=self.rt.settings.agent.get("tenant", {}).get("timezone", "UTC"),
            user_role=self.rt.settings.agent.get("user", {}).get("role", "customer facing professional"),
            today=iso()[:10],
        )
        if playbook and playbook.get("guidance"):
            system += f"\n\n# Playbook guidance\n{playbook['guidance']}"

        prompt = f"Request: {question}\n\n"
        if account_id:
            prompt += f"Account: {account_id}\n\n"
        prompt += "Evidence and analysis:\n\n" + ("\n\n".join(evidence) if evidence else "none retrieved")
        prompt += "\n\nAnswer using the output contract from your instructions."

        try:
            resp = self.rt.router.complete(
                [Message("user", prompt)], task="reasoning_deep", system=system,
                temperature=0.2, tenant_id=self.rt.tenant_id,
            )
            offline = resp.provider == "echo"
            text = resp.text if not offline else self._offline_answer(question, evidence)
            return text, f"{resp.provider}:{resp.model}", resp.usage.cost_usd, offline
        except Exception as e:  # noqa: BLE001
            log.warning("synthesis unavailable (%s), returning deterministic analysis", str(e)[:140])
            return self._offline_answer(question, evidence), "none", 0.0, True

    def _offline_answer(self, question: str, evidence: list[str]) -> str:
        header = (
            "No language model is configured, so this answer contains the deterministic analysis "
            "only. The scores, risk signals, forecasts and evidence below are real and computed "
            "from your data. Connect a model provider to get the narrative synthesis.\n"
        )
        return header + "\n" + "\n\n".join(e for e in evidence if not e.startswith("<untrusted"))[:6000]

    def _prefer_heuristic(self) -> bool:
        return self.rt.providers.configured() in ([], ["echo"])

    def _resolve_account(self, text: str) -> str | None:
        explicit = re.search(r"\b(ACC[-_][A-Z0-9-]+)\b", text, re.I)
        if explicit:
            found = self.rt.accounts.get(explicit.group(1).upper())
            if found:
                return found["account_id"]
        low = text.lower()
        best, best_len = None, 0
        for acct in self.rt.accounts.all():
            name = str(acct.get("name") or "")
            if name and name.lower() in low and len(name) > best_len:
                best, best_len = acct["account_id"], len(name)
        return best


def _render(data: Any, limit: int = 2400) -> str:
    if isinstance(data, dict) and "explanation" in data:
        return str(data["explanation"])[:limit]
    if isinstance(data, dict) and "rendered" in data:
        return str(data["rendered"])[:limit]
    if isinstance(data, dict) and "summary" in data:
        return str(data["summary"])[:limit]
    return json.dumps(data, indent=2, default=str)[:limit]


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return "You are a senior B2B customer experience agent. Be evidence led, specific and honest."
