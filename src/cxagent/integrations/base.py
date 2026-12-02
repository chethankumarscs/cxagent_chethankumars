"""Connector base class and the canonical account schema.

The canonical schema is the contract that keeps the rest of the system free of
vendor specific shapes. Salesforce opportunities, HubSpot deals and a CSV export all
normalise into the same dictionary, which is what lets the domain engine be written
once instead of once per CRM.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

from ..util.log import get_logger

log = get_logger("integrations")


class ConnectorError(Exception):
    pass


CANONICAL_ACCOUNT_FIELDS = [
    "account_id", "name", "segment", "industry", "region", "arr", "currency",
    "contract_start_date", "renewal_date", "contract_status", "payment_status",
    "lifecycle_stage", "onboarding_status", "licensed_seats", "active_users_30d",
    "active_users_prev_30d", "weekly_active_users", "feature_adoption",
    "success_criteria", "stakeholders", "tickets", "csat", "nps",
    "executive_sponsor_engaged", "renewal_conversation_started", "owner",
]


def canonical_account(raw: dict[str, Any], field_map: dict[str, str] | None = None) -> dict[str, Any]:
    """Map a vendor record into the canonical shape using a configured field map."""
    if not field_map:
        return {k: v for k, v in raw.items() if k in CANONICAL_ACCOUNT_FIELDS} or dict(raw)
    out: dict[str, Any] = {}
    for canonical, source in field_map.items():
        key = canonical.split(".", 1)[-1]
        if source in raw:
            out[key] = raw[source]
    return out


@dataclass
class ConnectorCapabilities:
    read: list[str] = field(default_factory=list)
    write: list[str] = field(default_factory=list)
    supports_webhooks: bool = False
    supports_incremental_sync: bool = False
    rate_limit_per_minute: int | None = None


class Connector(ABC):
    """Base connector.

    Contract notes:
      * `test_connection` must be safe to call at any time and must not write.
      * every read returns canonical shapes, never vendor shapes
      * every write declares its risk class so governance can gate it
      * all returned content is treated as untrusted by callers
    """

    kind: str = "generic"
    name: str = "connector"

    def __init__(self, config: dict[str, Any], secrets=None):
        self.config = config
        self.secrets = secrets
        self.enabled = bool(config.get("enabled", False))

    @abstractmethod
    def test_connection(self) -> tuple[bool, str]:
        ...

    def capabilities(self) -> ConnectorCapabilities:
        return ConnectorCapabilities()

    def fetch_accounts(self) -> Iterator[dict[str, Any]]:
        raise NotImplementedError(f"{self.name} does not support account sync")

    def fetch_documents(self) -> Iterator[dict[str, Any]]:
        raise NotImplementedError(f"{self.name} does not support document sync")

    def write_note(self, account_id: str, note: str) -> dict[str, Any]:
        raise NotImplementedError(f"{self.name} does not support writing notes")

    def send(self, payload: dict[str, Any]) -> dict[str, Any]:
        raise NotImplementedError(f"{self.name} does not support sending")

    def _secret(self, env_name: str, required: bool = True) -> str | None:
        if not self.secrets:
            import os

            value = os.environ.get(env_name)
        else:
            value = self.secrets.get(env_name)
        if required and not value:
            raise ConnectorError(
                f"{self.name}: required credential '{env_name}' is not set. "
                "Add it to your environment or secret manager, never to a config file."
            )
        return value


class ConnectorRegistry:
    def __init__(self):
        self._by_name: dict[str, Connector] = {}
        self._by_kind: dict[str, Connector] = {}

    def register(self, connector: Connector) -> None:
        self._by_name[connector.name] = connector
        self._by_kind.setdefault(connector.kind, connector)

    def get(self, name_or_kind: str) -> Connector | None:
        return self._by_name.get(name_or_kind) or self._by_kind.get(name_or_kind)

    def names(self) -> list[str]:
        return sorted(self._by_name)

    def test_all(self) -> dict[str, tuple[bool, str]]:
        return {name: c.test_connection() for name, c in self._by_name.items()}
