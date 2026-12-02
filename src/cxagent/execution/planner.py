"""Planning. Turns a goal into an ordered, governed sequence of tool calls.

Two planners, used together:

  * `Planner.from_playbook` compiles a declarative playbook YAML into a plan. This is
    the path used for anything repeatable, because a playbook is reviewable, testable
    and identical every time it runs.
  * `Planner.from_goal` asks a model to propose a plan from the available tools, for
    novel requests. Every proposed step is validated against the tool registry, so a
    model cannot invent a tool or an argument that does not exist.

Model proposed plans never bypass governance: the runner evaluates each step.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from ..models.base import Message
from ..util.log import get_logger

log = get_logger("execution.planner")

PLAN_PROMPT = """You are planning work for a B2B customer experience agent.

Goal: {goal}
Account context: {context}

Available tools:
{tools}

Produce a minimal plan. Rules:
- Use only the tools listed. Never invent a tool or an argument.
- Read before you write. Gather evidence before drafting or acting.
- Stop at the smallest plan that achieves the goal. Fewer steps is better.
- Return ONLY a JSON array. Each element: {{"tool": "<name>", "arguments": {{...}}, "why": "<one line>"}}
"""


@dataclass
class PlanStep:
    tool: str
    arguments: dict[str, Any] = field(default_factory=dict)
    why: str = ""
    depends_on: list[int] = field(default_factory=list)
    optional: bool = False


@dataclass
class Plan:
    goal: str
    steps: list[PlanStep] = field(default_factory=list)
    source: str = "model"
    warnings: list[str] = field(default_factory=list)

    def describe(self) -> str:
        lines = [f"Plan for: {self.goal} ({len(self.steps)} steps, from {self.source})"]
        for i, s in enumerate(self.steps, 1):
            lines.append(f"  {i}. {s.tool}({_args(s.arguments)}) {('- ' + s.why) if s.why else ''}")
        for w in self.warnings:
            lines.append(f"  warning: {w}")
        return "\n".join(lines)


class Planner:
    def __init__(self, runtime):
        self.rt = runtime

    def from_goal(self, goal: str, *, account_id: str | None = None, max_steps: int = 8) -> Plan:
        tools = "\n".join(
            f"- {t['name']} (risk: {t['risk']}): {t['description'][:110]}"
            for t in self.rt.tools.manifest()
        )
        context = json.dumps(
            {k: v for k, v in (self.rt.accounts.get(account_id) or {}).items()
             if k in ("account_id", "name", "segment", "lifecycle_stage", "renewal_date", "arr")},
            default=str,
        ) if account_id else "none"

        try:
            resp = self.rt.router.complete(
                [Message("user", PLAN_PROMPT.format(goal=goal, context=context, tools=tools))],
                task="reasoning_deep", temperature=0.1, tenant_id=self.rt.tenant_id,
            )
            steps = self._parse(resp.text, account_id)
        except Exception as e:  # noqa: BLE001
            log.warning("model planning unavailable (%s), using heuristic plan", str(e)[:140])
            return self.heuristic(goal, account_id)

        if not steps:
            return self.heuristic(goal, account_id)

        plan = Plan(goal=goal, steps=steps[:max_steps], source="model")
        if len(steps) > max_steps:
            plan.warnings.append(f"plan truncated from {len(steps)} to {max_steps} steps")
        return plan

    def from_playbook(self, playbook: dict[str, Any], *, account_id: str | None = None) -> Plan:
        steps: list[PlanStep] = []
        warnings: list[str] = []
        for raw in playbook.get("steps", []):
            tool = raw.get("tool")
            if not tool:
                continue
            try:
                self.rt.tools.get(tool)
            except KeyError:
                warnings.append(f"playbook references unknown tool '{tool}', step skipped")
                continue
            args = dict(raw.get("arguments") or {})
            if account_id and "account_id" in self.rt.tools.get(tool).input_schema.get("properties", {}):
                args.setdefault("account_id", account_id)
            steps.append(PlanStep(tool, args, raw.get("why", ""), raw.get("depends_on", []), bool(raw.get("optional"))))
        return Plan(goal=playbook.get("name", "playbook"), steps=steps, source="playbook", warnings=warnings)

    def heuristic(self, goal: str, account_id: str | None = None) -> Plan:
        """Deterministic fallback plan. Works with no model at all."""
        g = goal.lower()
        steps: list[PlanStep] = []
        a = {"account_id": account_id} if account_id else {}

        if not account_id or any(w in g for w in ("portfolio", "my accounts", "who needs", "attention", "today")):
            steps.append(PlanStep("portfolio_triage", {"limit": 10}, "rank the book by what needs attention"))
        if account_id:
            steps.append(PlanStep("get_account", a, "establish the facts"))
            steps.append(PlanStep("compute_health_score", a, "quantify current state"))
            steps.append(PlanStep("detect_risk_signals", a, "surface what is going wrong"))
            if any(w in g for w in ("renew", "commercial", "forecast", "contract")):
                steps.append(PlanStep("forecast_renewal", a, "assess the commercial position"))
            if any(w in g for w in ("expand", "upsell", "cross sell", "growth")):
                steps.append(PlanStep("find_expansion_opportunities", a, "find credible growth paths"))
            if any(w in g for w in ("meeting", "prepare", "brief", "qbr", "review")):
                steps.append(PlanStep("map_stakeholders", a, "know the room"))
                steps.append(PlanStep("measure_value_realisation", a, "bring evidence, not opinion"))
                steps.append(PlanStep("recall_account_history", a, "avoid repeating old conversations"))
            if any(w in g for w in ("why", "root cause", "declin", "drop")):
                steps.append(PlanStep("search_knowledge", {"query": goal, **a}, "look for documented causes"))
        return Plan(goal=goal, steps=steps or [PlanStep("portfolio_triage", {"limit": 10})], source="heuristic")

    def _parse(self, text: str, account_id: str | None) -> list[PlanStep]:
        m = re.search(r"\[.*\]", text, re.DOTALL)
        if not m:
            return []
        try:
            raw = json.loads(m.group(0))
        except json.JSONDecodeError:
            return []

        steps: list[PlanStep] = []
        for item in raw:
            if not isinstance(item, dict):
                continue
            tool = item.get("tool")
            try:
                spec = self.rt.tools.get(tool)
            except KeyError:
                log.warning("model proposed unknown tool '%s', dropping the step", tool)
                continue
            allowed = set(spec.input_schema.get("properties", {}))
            args = {k: v for k, v in (item.get("arguments") or {}).items() if k in allowed}
            if account_id and "account_id" in allowed:
                args.setdefault("account_id", account_id)
            steps.append(PlanStep(tool, args, str(item.get("why", ""))[:160]))
        return steps


def _args(args: dict[str, Any]) -> str:
    return ", ".join(f"{k}={str(v)[:30]}" for k, v in args.items())
