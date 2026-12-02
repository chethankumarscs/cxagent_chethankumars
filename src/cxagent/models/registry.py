"""Provider registry. Instantiates provider adapters from config/models.yaml."""
from __future__ import annotations

from typing import Any

from ..util.log import get_logger
from .base import ModelProvider
from .providers import KINDS

log = get_logger("models.registry")


class ProviderRegistry:
    def __init__(self, models_config: dict[str, Any]):
        self.config = models_config
        self._cache: dict[str, ModelProvider] = {}
        self._reachability: dict[str, bool] = {}

    def get(self, name: str) -> ModelProvider:
        if name in self._cache:
            return self._cache[name]
        spec = (self.config.get("providers") or {}).get(name)
        if not spec:
            raise KeyError(f"provider '{name}' is not defined in models.yaml")
        kind = spec.get("kind", "openai_compatible")
        cls = KINDS.get(kind)
        if not cls:
            raise KeyError(f"unknown provider kind '{kind}' for provider '{name}'")
        provider = cls(name, spec)
        self._cache[name] = provider
        return provider

    def names(self) -> list[str]:
        return list((self.config.get("providers") or {}).keys())

    def configured(self) -> list[str]:
        """Providers that can actually serve a request right now.

        A key being present is not the same as a provider being reachable. Local
        providers in particular are often configured but not running, and discovering
        that through three rounds of HTTP retries on every call is unacceptable, so
        reachability is probed once per process and cached.
        """
        import os

        out = []
        for name in self.names():
            spec = self.config["providers"][name]
            env = spec.get("api_key_env")
            if env and not os.environ.get(env):
                continue
            if spec.get("kind") == "ollama" and not self._reachable(name):
                continue
            out.append(name)
        return out

    def _reachable(self, name: str) -> bool:
        if name in self._reachability:
            return self._reachability[name]
        ok, detail = self.get(name).health_check()
        self._reachability[name] = ok
        if not ok:
            log.info("provider '%s' is configured but not reachable: %s", name, detail[:120])
        return ok

    def health(self) -> dict[str, tuple[bool, str]]:
        return {name: self.get(name).health_check() for name in self.names()}
