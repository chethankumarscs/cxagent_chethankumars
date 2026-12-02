"""Generic REST connector.

Covers the long tail: any internal system with an HTTP API, any vendor without a
dedicated adapter. Endpoints, pagination style, auth and field mapping are all
configuration, so adding a new system is a YAML change rather than a code change.
"""
from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from ..util.http import request_json
from ..util.log import get_logger
from .base import Connector, ConnectorCapabilities, ConnectorError, canonical_account

log = get_logger("integrations.rest")


class GenericRESTConnector(Connector):
    kind = "custom"
    name = "generic_rest"

    def __init__(self, config: dict[str, Any], secrets=None):
        super().__init__(config, secrets)
        import os

        base_env = config.get("base_url_env")
        self.base_url = (os.environ.get(base_env, "") if base_env else config.get("base_url", "")).rstrip("/")
        self.endpoints = config.get("endpoints") or {}
        self.field_map = config.get("field_map") or {}

    def _headers(self) -> dict[str, str]:
        auth = self.config.get("auth") or {}
        kind = auth.get("type", "bearer")
        if kind == "bearer":
            return {"Authorization": f"Bearer {self._secret(auth.get('token_env', ''))}"}
        if kind == "api_key":
            header = auth.get("header", "X-API-Key")
            return {header: self._secret(auth.get("key_env", ""))}
        if kind == "basic":
            import base64

            user = self._secret(auth.get("user_env", ""))
            password = self._secret(auth.get("password_env", ""))
            token = base64.b64encode(f"{user}:{password}".encode()).decode()
            return {"Authorization": f"Basic {token}"}
        return {}

    def test_connection(self) -> tuple[bool, str]:
        if not self.base_url:
            return False, "base_url is not configured"
        probe = next(iter(self.endpoints.values()), None)
        if not probe:
            return False, "no endpoints configured"
        try:
            request_json(f"{self.base_url}{probe['path']}", method=probe.get("method", "GET"),
                         headers=self._headers(), timeout=15, max_retries=1)
            return True, f"reachable at {self.base_url}"
        except Exception as e:  # noqa: BLE001
            return False, str(e)[:200]

    def capabilities(self) -> ConnectorCapabilities:
        return ConnectorCapabilities(read=list(self.endpoints), supports_incremental_sync=True)

    def fetch_accounts(self) -> Iterator[dict[str, Any]]:
        ep = self.endpoints.get("list_accounts")
        if not ep:
            raise ConnectorError("no 'list_accounts' endpoint configured")
        for row in self._paginate(ep):
            yield canonical_account(row, self.field_map)

    def _paginate(self, endpoint: dict[str, Any]) -> Iterator[dict[str, Any]]:
        url = f"{self.base_url}{endpoint['path']}"
        style = endpoint.get("paginate")
        cursor: str | None = None
        page = 1
        seen = 0
        max_items = int(self.config.get("max_items", 10000))

        while True:
            target = url
            if style == "cursor" and cursor:
                target = f"{url}?cursor={cursor}"
            elif style == "page":
                target = f"{url}?page={page}"

            data = request_json(target, method=endpoint.get("method", "GET"), headers=self._headers(), timeout=30)
            items = data.get("data") or data.get("results") or data.get("items") or []
            if isinstance(data, list):
                items = data
            for item in items:
                yield item
                seen += 1
                if seen >= max_items:
                    log.warning("pagination stopped at max_items=%d", max_items)
                    return
            if style == "cursor":
                cursor = data.get("next_cursor") or data.get("nextCursor")
                if not cursor:
                    return
            elif style == "page":
                if not items:
                    return
                page += 1
            else:
                return
