"""Credential access. The only component permitted to read secret material.

Resolution order: explicit override, OS keyring when available, environment, .env
file. Values are never logged, never written to memory, never placed in a prompt,
and never returned by any API route.
"""
from __future__ import annotations

import os
from pathlib import Path

from ..util.log import get_logger

log = get_logger("governance.secrets")


class SecretStore:
    def __init__(self, env_file: str | Path | None = None, use_keyring: bool = True):
        self._overrides: dict[str, str] = {}
        self._use_keyring = use_keyring
        if env_file:
            self._load_env_file(Path(env_file))

    def _load_env_file(self, path: Path) -> None:
        if not path.exists():
            return
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip().strip("\"'"))
        log.info("loaded environment file %s (%d keys present)", path.name, len(os.environ))

    def set_override(self, name: str, value: str) -> None:
        self._overrides[name] = value

    def get(self, name: str, *, required: bool = False) -> str | None:
        if name in self._overrides:
            return self._overrides[name]
        if self._use_keyring:
            value = self._from_keyring(name)
            if value:
                return value
        value = os.environ.get(name)
        if required and not value:
            raise RuntimeError(
                f"required secret '{name}' is not set. Add it to your environment or secret manager. "
                "Never put it in a config file."
            )
        return value

    def _from_keyring(self, name: str) -> str | None:
        try:
            import keyring  # type: ignore
        except ImportError:
            return None
        try:
            return keyring.get_password("cx-agent-os", name)
        except Exception:  # noqa: BLE001
            return None

    def present(self, names: list[str]) -> dict[str, bool]:
        """Report which secrets exist without revealing any value."""
        return {n: bool(self.get(n)) for n in names}

    def __repr__(self) -> str:  # defensive: never print contents
        return f"<SecretStore overrides={len(self._overrides)} keyring={self._use_keyring}>"
