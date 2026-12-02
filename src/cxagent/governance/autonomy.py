"""Autonomy engine. The single chokepoint for "may this action run".

Every side effecting call in the system passes through `AutonomyEngine.evaluate`.
It fails closed: an action with no declared risk class is treated as high risk and
requires approval. Policy comes from config/autonomy.yaml, never from a prompt.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from ..util.log import get_logger

log = get_logger("governance.autonomy")

LEVEL_ORDER = {"advisor": 0, "copilot": 1, "operator": 2, "autopilot": 3}


class Verdict(str, Enum):
    ALLOW = "allow"
    NEEDS_APPROVAL = "needs_approval"
    DENY = "deny"


@dataclass
class Decision:
    verdict: Verdict
    reason: str
    risk_class: str
    requires_dual_control: bool = False
    approvers: list[str] = field(default_factory=list)
    confirmation_phrase_required: bool = False
    audit_required: bool = True

    @property
    def allowed(self) -> bool:
        return self.verdict is Verdict.ALLOW


class AutonomyEngine:
    def __init__(self, policy: dict[str, Any], level: str = "copilot"):
        self.policy = policy
        self.level = level if level in LEVEL_ORDER else policy.get("default_level", "copilot")
        self._index = self._build_index()
        self._never = set(policy.get("never", []))
        self._autopilot = policy.get("autopilot", {}) or {}

    def _build_index(self) -> dict[str, tuple[str, dict[str, Any]]]:
        idx: dict[str, tuple[str, dict[str, Any]]] = {}
        for class_name, spec in (self.policy.get("risk_classes") or {}).items():
            for action in spec.get("examples", []) or []:
                idx[action] = (class_name, spec)
        return idx

    def classify(self, action: str, declared_class: str | None = None) -> tuple[str, dict[str, Any]]:
        if declared_class:
            spec = (self.policy.get("risk_classes") or {}).get(declared_class)
            if spec:
                return declared_class, spec
        if action in self._index:
            return self._index[action]
        # Fail closed. Unknown actions are high risk.
        return "high", {
            "description": "unclassified action, treated as high risk",
            "reversible": False,
            "min_level": "operator",
            "requires_approval": True,
        }

    def evaluate(
        self,
        action: str,
        *,
        declared_class: str | None = None,
        level: str | None = None,
        account_id: str | None = None,
        has_approval: bool = False,
        unattended: bool = False,
    ) -> Decision:
        if action in self._never:
            return Decision(Verdict.DENY, f"'{action}' is on the hard stop list and never executes", "never")

        effective_level = self._effective_level(level or self.level, account_id)
        risk_class, spec = self.classify(action, declared_class)

        min_level = spec.get("min_level", "operator")
        if LEVEL_ORDER.get(effective_level, 0) < LEVEL_ORDER.get(min_level, 2):
            return Decision(
                Verdict.DENY,
                f"action '{action}' needs level '{min_level}', current level is '{effective_level}'",
                risk_class,
            )

        if unattended:
            if spec.get("never_autopilot"):
                return Decision(Verdict.DENY, f"risk class '{risk_class}' may never run unattended", risk_class)
            if action not in (self._autopilot.get("allowlist") or []):
                return Decision(
                    Verdict.DENY,
                    f"'{action}' is not on the autopilot allowlist",
                    risk_class,
                )
            if not spec.get("reversible", False):
                return Decision(Verdict.DENY, f"'{action}' is irreversible and cannot run unattended", risk_class)

        needs_approval = bool(spec.get("requires_approval", False))
        if needs_approval and not has_approval:
            return Decision(
                Verdict.NEEDS_APPROVAL,
                f"risk class '{risk_class}' requires human approval before execution",
                risk_class,
                requires_dual_control=bool(spec.get("dual_control", False)),
                approvers=list(spec.get("approvers", []) or []),
                confirmation_phrase_required=bool(spec.get("confirmation_phrase_required", False)),
            )

        return Decision(
            Verdict.ALLOW,
            f"permitted at level '{effective_level}' for risk class '{risk_class}'",
            risk_class,
            audit_required=spec.get("audit") == "required" or risk_class != "read_internal",
        )

    def _effective_level(self, level: str, account_id: str | None) -> str:
        """Account overrides may only tighten, never loosen."""
        if not account_id:
            return level
        for override in (self.policy.get("account_overrides") or {}).values():
            if override.get("account_id") == account_id:
                o = override.get("level", level)
                if LEVEL_ORDER.get(o, 9) < LEVEL_ORDER.get(level, 0):
                    log.info("account %s override tightens level to %s", account_id, o)
                    return o
        return level
