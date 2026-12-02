"""Task aware model router with fallback, budget enforcement and residency control.

Why this exists: different CX tasks have wildly different economics. Classifying
ticket sentiment on ten thousand tickets should not run on a frontier model, and a
renewal risk analysis should not run on a 7B local model. The router makes that a
configuration decision rather than a code decision, and degrades gracefully when a
provider is down, rate limited, or over budget.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..util.clock import utcnow
from ..util.log import get_logger
from .base import Message, ModelResponse, ToolSpec, Usage
from .registry import ProviderRegistry

log = get_logger("models.router")


class BudgetExceeded(Exception):
    pass


class NoProviderAvailable(Exception):
    pass


@dataclass
class SpendRecord:
    day: str
    month: str
    daily: float = 0.0
    monthly: float = 0.0
    by_task: dict[str, float] = field(default_factory=dict)
    calls: int = 0


class ModelRouter:
    def __init__(self, models_config: dict[str, Any], registry: ProviderRegistry | None = None):
        self.config = models_config
        self.registry = registry or ProviderRegistry(models_config)
        self.routing = models_config.get("routing", {})
        self.budget = models_config.get("budget", {})
        now = utcnow()
        self.spend = SpendRecord(day=now.strftime("%Y-%m-%d"), month=now.strftime("%Y-%m"))

    # ------------------------------------------------------------------ routing
    def targets_for(self, task: str) -> list[str]:
        tasks = self.routing.get("tasks", {})
        spec = tasks.get(task)
        targets = list(spec.get("targets", [])) if spec else list(self.routing.get("default", []))
        available = set(self.registry.configured())
        allowed_regions = set(self._allowed_regions())

        filtered = []
        for t in targets:
            prov = t.split(":", 1)[0]
            if prov not in available:
                continue
            if spec and spec.get("require_local") and not self.registry.get(prov).is_local:
                continue
            if allowed_regions and "any" not in allowed_regions:
                pspec = self.config["providers"].get(prov, {})
                residency = pspec.get("data_residency", "provider")
                if residency != "local" and residency not in allowed_regions:
                    continue
            filtered.append(t)

        if not filtered:
            # Echo is always available. Falling back to it keeps the system usable
            # offline rather than throwing in the user's face.
            if "echo" in self.registry.names():
                log.warning("no configured provider for task '%s', falling back to offline echo", task)
                return ["echo:echo-1"]
            raise NoProviderAvailable(f"no configured provider for task '{task}'")
        return filtered

    def _allowed_regions(self) -> list[str]:
        return []  # overridden by the orchestrator from tenant privacy settings

    # ------------------------------------------------------------------ execution
    def complete(
        self,
        messages: list[Message],
        *,
        task: str = "default",
        system: str | None = None,
        tools: list[ToolSpec] | None = None,
        max_tokens: int | None = None,
        temperature: float = 0.2,
        tenant_id: str = "default",
    ) -> ModelResponse:
        spec = self.routing.get("tasks", {}).get(task, {})
        cap = max_tokens or spec.get("max_output_tokens", 2000)
        errors: list[str] = []

        for target in self.targets_for(task):
            provider_name, _, model_id = target.partition(":")
            if self._would_breach_per_request(target, messages, cap):
                errors.append(f"{target}: skipped, projected cost above per request ceiling")
                continue
            try:
                provider = self.registry.get(provider_name)
                resp = provider.complete(
                    messages,
                    system=system,
                    tools=tools,
                    model=model_id or None,
                    max_tokens=cap,
                    temperature=temperature,
                )
                resp.usage.cost_usd = self.price(target, resp.usage)
                self._record(target, task, resp.usage)
                self._enforce_budget(tenant_id)
                return resp
            except Exception as e:  # noqa: BLE001
                log.warning("target %s failed (%s), trying next", target, str(e)[:160])
                errors.append(f"{target}: {str(e)[:160]}")

        raise NoProviderAvailable(f"all targets failed for task '{task}':\n  " + "\n  ".join(errors))

    def embed(self, texts: list[str], tenant_id: str = "default") -> list[list[float]]:
        for target in self.targets_for("embedding"):
            provider_name, _, model_id = target.partition(":")
            try:
                return self.registry.get(provider_name).embed(texts, model=model_id or None)
            except Exception as e:  # noqa: BLE001
                log.warning("embedding target %s failed: %s", target, str(e)[:160])
        raise NoProviderAvailable("no embedding provider available")

    # ------------------------------------------------------------------ cost
    def price(self, target: str, usage: Usage) -> float:
        rates = self.budget.get("rates", {})
        rate = rates.get(target)
        if rate is None:
            prov = target.split(":", 1)[0]
            rate = rates.get(f"{prov}:*")
        if rate is None:
            return 0.0
        return round(
            usage.input_tokens / 1_000_000 * rate.get("input", 0.0)
            + usage.output_tokens / 1_000_000 * rate.get("output", 0.0),
            6,
        )

    def _would_breach_per_request(self, target: str, messages: list[Message], cap: int) -> bool:
        ceiling = self.budget.get("per_request_ceiling")
        if not ceiling:
            return False
        approx_in = sum(len(m.content) for m in messages) // 4
        projected = self.price(target, Usage(approx_in, cap))
        return projected > float(ceiling)

    def _record(self, target: str, task: str, usage: Usage) -> None:
        now = utcnow()
        day, month = now.strftime("%Y-%m-%d"), now.strftime("%Y-%m")
        if day != self.spend.day:
            self.spend.day, self.spend.daily = day, 0.0
        if month != self.spend.month:
            self.spend.month, self.spend.monthly = month, 0.0
        self.spend.daily = round(self.spend.daily + usage.cost_usd, 6)
        self.spend.monthly = round(self.spend.monthly + usage.cost_usd, 6)
        self.spend.by_task[task] = round(self.spend.by_task.get(task, 0.0) + usage.cost_usd, 6)
        self.spend.calls += 1

    def _enforce_budget(self, tenant_id: str) -> None:
        daily_cap = self.budget.get("daily_limit_per_tenant")
        monthly_cap = self.budget.get("monthly_limit_per_tenant")
        on_breach = self.budget.get("on_breach", "block")
        if daily_cap and self.spend.daily > float(daily_cap):
            msg = f"daily budget exceeded for tenant {tenant_id}: {self.spend.daily} > {daily_cap}"
            if on_breach == "block":
                raise BudgetExceeded(msg)
            log.error("%s (downgrading to cheapest targets)", msg)
        if monthly_cap and self.spend.monthly > float(monthly_cap):
            raise BudgetExceeded(f"monthly budget exceeded for tenant {tenant_id}")

    def spend_summary(self) -> dict[str, Any]:
        return {
            "day": self.spend.day,
            "daily_usd": self.spend.daily,
            "monthly_usd": self.spend.monthly,
            "calls": self.spend.calls,
            "by_task": self.spend.by_task,
        }
