"""Configuration loading and validation.

One `Settings` object per process, carrying tenant context, model routing policy,
autonomy policy and integration configuration. Validation fails loudly at startup
rather than quietly at runtime.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .util.log import get_logger
from .util.yamlio import load

log = get_logger("config")

REPO_ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = REPO_ROOT / "config"


class ConfigError(Exception):
    pass


@dataclass
class Settings:
    agent: dict[str, Any] = field(default_factory=dict)
    models: dict[str, Any] = field(default_factory=dict)
    autonomy: dict[str, Any] = field(default_factory=dict)
    integrations: dict[str, Any] = field(default_factory=dict)
    mcp: dict[str, Any] = field(default_factory=dict)
    data_dir: Path = REPO_ROOT / "data"

    # ----- convenience accessors -------------------------------------------------
    @property
    def tenant_id(self) -> str:
        return self.agent.get("tenant", {}).get("id", "default")

    @property
    def autonomy_level(self) -> str:
        return self.agent.get("agent", {}).get("autonomy_level", "copilot")

    @property
    def agent_name(self) -> str:
        return self.agent.get("agent", {}).get("name", "CX Agent")

    @property
    def health_weights(self) -> dict[str, float]:
        return self.agent.get("metrics", {}).get("health_weights", {})

    @property
    def segments(self) -> list[dict[str, Any]]:
        return self.agent.get("customers", {}).get("segments", [])

    def segment_for_arr(self, arr: float) -> str:
        """Resolve a segment id from ARR using the configured definitions."""
        ordered = sorted(
            self.segments,
            key=lambda s: _lower_bound(s.get("definition", "")),
            reverse=True,
        )
        for seg in ordered:
            if arr >= _lower_bound(seg.get("definition", "")):
                return seg["id"]
        return ordered[-1]["id"] if ordered else "unsegmented"

    def db_path(self) -> Path:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        return self.data_dir / f"{self.tenant_id}.db"


def _lower_bound(definition: str) -> float:
    """Extract the lowest numeric threshold from a segment definition string."""
    import re

    nums = [float(n) for n in re.findall(r"\d+(?:\.\d+)?", definition)]
    return min(nums) if nums else 0.0


def load_settings(
    config_dir: str | Path | None = None,
    agent_file: str | None = None,
    data_dir: str | Path | None = None,
) -> Settings:
    cdir = Path(config_dir) if config_dir else CONFIG_DIR
    agent_path = Path(agent_file) if agent_file else cdir / "agent.yaml"
    if not agent_path.exists():
        agent_path = cdir / "agent.example.yaml"
        log.warning("agent.yaml not found, falling back to agent.example.yaml")

    integrations_path = cdir / "integrations.yaml"
    if not integrations_path.exists():
        integrations_path = cdir / "integrations.example.yaml"

    s = Settings(
        agent=load(agent_path),
        models=load(cdir / "models.yaml"),
        autonomy=load(cdir / "autonomy.yaml"),
        integrations=load(integrations_path),
        mcp=load(cdir / "mcp.json"),
        data_dir=Path(data_dir) if data_dir else REPO_ROOT / "data",
    )
    validate(s)
    return s


def validate(s: Settings) -> None:
    errors: list[str] = []

    if not s.agent.get("tenant", {}).get("id"):
        errors.append("agent.tenant.id is required")

    level = s.autonomy_level
    if level not in s.autonomy.get("levels", []):
        errors.append(f"agent.agent.autonomy_level '{level}' is not a declared level")

    weights = s.health_weights
    if weights:
        total = round(sum(weights.values()), 6)
        if abs(total - 1.0) > 1e-6:
            errors.append(f"metrics.health_weights must sum to 1.0, got {total}")

    routing = s.models.get("routing", {})
    if not routing.get("default"):
        errors.append("models.routing.default is required")
    providers = s.models.get("providers", {})
    for task, spec in routing.get("tasks", {}).items():
        for target in spec.get("targets", []):
            prov = target.split(":", 1)[0]
            if prov not in providers:
                errors.append(f"routing task '{task}' references unknown provider '{prov}'")

    # Secrets must never be written literally into config.
    for name, conn in (s.integrations.get("connectors") or {}).items():
        auth = conn.get("auth") or {}
        for k, v in auth.items():
            if k.endswith("_env"):
                continue
            if k in {"token", "api_key", "secret", "password", "client_secret"} and v:
                errors.append(
                    f"connector '{name}' contains a literal secret in auth.{k}. "
                    "Use '{k}_env' and keep the value in the environment."
                )

    if errors:
        raise ConfigError("Configuration invalid:\n  - " + "\n  - ".join(errors))
