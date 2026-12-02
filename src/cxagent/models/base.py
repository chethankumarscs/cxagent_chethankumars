"""Provider neutral model interface.

Everything above this layer speaks `Message`, `ToolSpec` and `ModelResponse`.
Nothing above this layer knows a provider exists. Adding a provider means adding
one file in `providers/` and one entry in `config/models.yaml`.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Literal

Role = Literal["system", "user", "assistant", "tool"]


@dataclass
class Message:
    role: Role
    content: str
    name: str | None = None
    tool_call_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"role": self.role, "content": self.content}
        if self.name:
            d["name"] = self.name
        if self.tool_call_id:
            d["tool_call_id"] = self.tool_call_id
        return d


@dataclass
class ToolSpec:
    name: str
    description: str
    input_schema: dict[str, Any]


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0

    def __add__(self, other: Usage) -> Usage:
        return Usage(
            self.input_tokens + other.input_tokens,
            self.output_tokens + other.output_tokens,
            round(self.cost_usd + other.cost_usd, 6),
        )


@dataclass
class ModelResponse:
    text: str
    model: str
    provider: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    usage: Usage = field(default_factory=Usage)
    stop_reason: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)
    latency_ms: int = 0


class ModelProvider(ABC):
    """Base class for every provider adapter."""

    kind: str = "abstract"

    def __init__(self, name: str, spec: dict[str, Any]):
        self.name = name
        self.spec = spec
        self.base_url = (spec.get("base_url") or "").rstrip("/")
        self.supports: set[str] = set(spec.get("supports") or [])

    @abstractmethod
    def complete(
        self,
        messages: list[Message],
        *,
        system: str | None = None,
        tools: list[ToolSpec] | None = None,
        model: str | None = None,
        max_tokens: int = 2000,
        temperature: float = 0.2,
        timeout: int = 90,
    ) -> ModelResponse:
        ...

    def embed(self, texts: list[str], model: str | None = None) -> list[list[float]]:
        raise NotImplementedError(f"provider '{self.name}' does not support embeddings")

    @property
    def is_local(self) -> bool:
        return "local" in self.supports

    def available_models(self) -> list[str]:
        return [m["id"] for m in self.spec.get("available", []) if "id" in m]

    def health_check(self) -> tuple[bool, str]:
        """Cheap liveness probe. Overridden where a models endpoint exists."""
        return True, "no health check implemented"

    def _api_key(self) -> str | None:
        import os

        env = self.spec.get("api_key_env")
        return os.environ.get(env) if env else None
