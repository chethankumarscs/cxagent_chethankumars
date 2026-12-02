"""Tool registry with mandatory risk declaration.

A tool that does not declare `risk`, `scopes` and `reversible` is rejected at
registration. This is deliberate friction: the governance layer can only protect
actions it knows about, and an undeclared tool is an ungoverned tool.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from ..models.base import ToolSpec
from ..util.log import get_logger

log = get_logger("tools")


@dataclass
class ToolResult:
    ok: bool
    data: Any = None
    error: str | None = None
    untrusted: bool = False
    source: str = ""
    cost_usd: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {"ok": self.ok, "data": self.data, "error": self.error, "source": self.source}


@dataclass
class Tool:
    name: str
    description: str
    input_schema: dict[str, Any]
    handler: Callable[..., ToolResult]
    risk: str                       # risk class from config/autonomy.yaml
    scopes: list[str]               # RBAC scopes required
    reversible: bool
    returns_untrusted: bool = False  # output comes from outside the trust boundary
    idempotent: bool = True
    supports_dry_run: bool = False
    tags: list[str] = field(default_factory=list)

    def spec(self) -> ToolSpec:
        return ToolSpec(self.name, self.description, self.input_schema)


class ToolRegistry:
    def __init__(self):
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        missing = [f for f in ("risk", "scopes") if not getattr(tool, f, None)]
        if missing:
            raise ValueError(f"tool '{tool.name}' is missing required governance metadata: {missing}")
        if tool.reversible is None:
            raise ValueError(f"tool '{tool.name}' must declare 'reversible'")
        if tool.name in self._tools:
            raise ValueError(f"tool '{tool.name}' is already registered")
        self._tools[tool.name] = tool
        log.debug("registered tool %s (risk=%s)", tool.name, tool.risk)

    def get(self, name: str) -> Tool:
        if name not in self._tools:
            raise KeyError(f"unknown tool '{name}'")
        return self._tools[name]

    def names(self) -> list[str]:
        return sorted(self._tools)

    def specs(self, allowed: list[str] | None = None) -> list[ToolSpec]:
        return [t.spec() for n, t in sorted(self._tools.items()) if allowed is None or n in allowed]

    def for_scopes(self, scopes: set[str]) -> list[str]:
        import fnmatch

        out = []
        for name, tool in self._tools.items():
            if all(any(fnmatch.fnmatch(req, g) for g in scopes) for req in tool.scopes):
                out.append(name)
        return sorted(out)

    def manifest(self) -> list[dict[str, Any]]:
        return [
            {"name": t.name, "risk": t.risk, "scopes": t.scopes, "reversible": t.reversible,
             "untrusted_output": t.returns_untrusted, "description": t.description}
            for t in sorted(self._tools.values(), key=lambda x: x.name)
        ]


def build_default_registry(ctx) -> ToolRegistry:
    """Register the built in CX toolset against a runtime context."""
    from .builtin import register_builtin

    reg = ToolRegistry()
    register_builtin(reg, ctx)
    return reg
