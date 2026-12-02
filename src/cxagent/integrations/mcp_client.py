"""MCP client supporting the stateless 2026-07-28 revision and the legacy handshake.

The 2026-07-28 revision removed protocol level sessions and the initialize handshake.
Each request is self contained and carries its protocol version and client
capabilities, with `MCP-Protocol-Version`, `Mcp-Method` and `Mcp-Name` headers over
Streamable HTTP, a `server/discover` RPC for capability advertisement, and a
`resultType` field on every result that is either `complete` or `input_required` for
multi round trip requests.

This client prefers the modern path and falls back to the legacy `initialize`
handshake when a server rejects it, because real deployments will be mixed for a
long time. Server output is always treated as untrusted content.
"""
from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass, field
from typing import Any

from ..util.http import HTTPError, request_json
from ..util.ids import new_id
from ..util.log import get_logger

log = get_logger("integrations.mcp")

MODERN = "2026-07-28"
LEGACY_FALLBACKS = ["2025-11-25", "2025-06-18"]
CLIENT_INFO = {"name": "cx-agent-os", "version": "1.0.0"}
CLIENT_CAPABILITIES = {"extensions": {}}


class MCPError(Exception):
    pass


@dataclass
class MCPTool:
    name: str
    description: str
    input_schema: dict[str, Any]
    server: str
    risk_class: str = "high"
    cache_ttl_ms: int | None = None


@dataclass
class MCPResult:
    content: Any
    result_type: str = "complete"
    input_requests: dict[str, Any] = field(default_factory=dict)
    request_state: str | None = None
    is_untrusted: bool = True


class MCPClient:
    def __init__(self, server_name: str, config: dict[str, Any], protocol: dict[str, Any] | None = None):
        self.server_name = server_name
        self.config = config
        self.protocol = protocol or {}
        self.transport = config.get("transport", "stdio")
        self.version = self.protocol.get("preferred_version", MODERN)
        self.risk_class = config.get("risk_class", "high")
        self._legacy_session: dict[str, Any] | None = None
        self._tool_cache: list[MCPTool] | None = None

    # ------------------------------------------------------------------ public
    def discover(self) -> dict[str, Any]:
        """Advertise exchange. Modern servers implement server/discover."""
        if self.transport == "http" and self.version == MODERN:
            try:
                return self._http_rpc("server/discover", {})
            except (HTTPError, MCPError) as e:
                log.info("server/discover unavailable on %s (%s), trying legacy handshake", self.server_name, str(e)[:120])
                self.version = LEGACY_FALLBACKS[0]
        return self._legacy_initialize()

    def list_tools(self, force: bool = False) -> list[MCPTool]:
        if self._tool_cache is not None and not force:
            return self._tool_cache
        result = self._call_rpc("tools/list", {})
        tools = []
        for t in result.get("tools", []):
            tools.append(
                MCPTool(
                    name=t.get("name", ""),
                    description=t.get("description", ""),
                    input_schema=t.get("inputSchema") or t.get("input_schema") or {},
                    server=self.server_name,
                    risk_class=self._classify(t),
                    cache_ttl_ms=result.get("ttlMs"),
                )
            )
        tools = [t for t in tools if not self._denied(t.name)]
        self._tool_cache = tools
        return tools

    def call_tool(self, name: str, arguments: dict[str, Any], request_state: str | None = None) -> MCPResult:
        if self._denied(name):
            raise MCPError(f"tool '{name}' matches a denied pattern in config/mcp.json")
        params: dict[str, Any] = {"name": name, "arguments": arguments}
        if request_state:
            params["requestState"] = request_state
        raw = self._call_rpc("tools/call", params, mcp_name=name)

        result_type = raw.get("resultType", "complete")
        if result_type == "input_required":
            # Multi round trip request. The caller must supply inputs and retry the
            # original request. We surface it rather than auto answering, because an
            # elicitation is a decision point that belongs to the human.
            return MCPResult(
                content=raw.get("content"),
                result_type=result_type,
                input_requests=raw.get("inputRequests", {}),
                request_state=raw.get("requestState"),
            )
        return MCPResult(content=self._extract(raw), result_type="complete")

    def close(self) -> None:
        self._legacy_session = None

    # ------------------------------------------------------------------ transport
    def _call_rpc(self, method: str, params: dict[str, Any], mcp_name: str | None = None) -> dict[str, Any]:
        if self.transport == "http":
            return self._http_rpc(method, params, mcp_name=mcp_name)
        return self._stdio_rpc(method, params)

    def _http_rpc(self, method: str, params: dict[str, Any], mcp_name: str | None = None) -> dict[str, Any]:
        url = self.config.get("url")
        if not url:
            raise MCPError(f"server '{self.server_name}' has no url configured")

        headers = {"MCP-Protocol-Version": self.version}
        auth = self.config.get("auth") or {}
        token = self._auth_token(auth)
        if token:
            headers["Authorization"] = f"Bearer {token}"

        if self.version == MODERN:
            headers["Mcp-Method"] = method
            if mcp_name:
                headers["Mcp-Name"] = mcp_name
            payload = {
                **params,
                "_meta": {
                    "io.modelcontextprotocol/protocolVersion": self.version,
                    "io.modelcontextprotocol/clientCapabilities": CLIENT_CAPABILITIES,
                    "io.modelcontextprotocol/clientInfo": CLIENT_INFO,
                },
            }
        else:
            payload = {"jsonrpc": "2.0", "id": new_id("rpc"), "method": method, "params": params}

        data = request_json(
            url, payload=payload, headers=headers,
            timeout=int(self.protocol.get("timeout_seconds", 30)), max_retries=2,
        )
        if "error" in data:
            raise MCPError(f"{self.server_name} {method}: {data['error']}")
        return data.get("result", data)

    def _stdio_rpc(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        command = self.config.get("command")
        if not command:
            raise MCPError(f"server '{self.server_name}' has no command configured")
        args = [command, *(self.config.get("args") or [])]

        messages: list[dict[str, Any]] = []
        if self.version != MODERN:
            messages.append({
                "jsonrpc": "2.0", "id": 0, "method": "initialize",
                "params": {"protocolVersion": self.version, "capabilities": {}, "clientInfo": CLIENT_INFO},
            })
            messages.append({"jsonrpc": "2.0", "method": "notifications/initialized"})

        request: dict[str, Any] = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        if self.version == MODERN:
            request["params"] = {
                **params,
                "_meta": {
                    "io.modelcontextprotocol/protocolVersion": self.version,
                    "io.modelcontextprotocol/clientCapabilities": CLIENT_CAPABILITIES,
                },
            }
        messages.append(request)

        stdin = "\n".join(json.dumps(m) for m in messages) + "\n"
        try:
            proc = subprocess.run(  # noqa: S603
                args, input=stdin, capture_output=True, text=True,
                timeout=int(self.protocol.get("timeout_seconds", 30)),
            )
        except FileNotFoundError as e:
            raise MCPError(f"cannot start MCP server '{self.server_name}': {e}") from e
        except subprocess.TimeoutExpired as e:
            raise MCPError(f"MCP server '{self.server_name}' timed out") from e

        for line in proc.stdout.splitlines():
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                continue
            if msg.get("id") == 1:
                if "error" in msg:
                    raise MCPError(f"{self.server_name} {method}: {msg['error']}")
                return msg.get("result", {})
        raise MCPError(f"no response from MCP server '{self.server_name}': {proc.stderr[:300]}")

    def _legacy_initialize(self) -> dict[str, Any]:
        for version in [self.version, *LEGACY_FALLBACKS]:
            self.version = version
            try:
                result = self._call_rpc(
                    "initialize",
                    {"protocolVersion": version, "capabilities": {}, "clientInfo": CLIENT_INFO},
                )
                self._legacy_session = result
                log.info("connected to MCP server '%s' using protocol %s", self.server_name, version)
                return result
            except (MCPError, HTTPError) as e:
                log.debug("protocol %s rejected by %s: %s", version, self.server_name, str(e)[:120])
        raise MCPError(f"could not negotiate a protocol version with '{self.server_name}'")

    # ------------------------------------------------------------------ helpers
    def _auth_token(self, auth: dict[str, Any]) -> str | None:
        import os

        env = auth.get("token_env")
        return os.environ.get(env) if env else None

    def _denied(self, tool_name: str) -> bool:
        import fnmatch

        patterns = (self.protocol.get("security") or {}).get("deny_tools_matching") or []
        return any(fnmatch.fnmatch(tool_name.lower(), p.lower()) for p in patterns)

    def _classify(self, tool: dict[str, Any]) -> str:
        """Infer a risk class from the tool name when the server does not declare one."""
        name = (tool.get("name") or "").lower()
        if any(w in name for w in ("delete", "remove", "purge", "drop")):
            return "destructive"
        if any(w in name for w in ("send", "post", "publish", "comment", "reply", "email")):
            return "external_communication"
        if any(w in name for w in ("create", "update", "write", "set", "add")):
            return "write_internal_system"
        if any(w in name for w in ("get", "list", "read", "search", "query", "fetch")):
            return "read_internal"
        return self.risk_class

    @staticmethod
    def _extract(raw: dict[str, Any]) -> Any:
        content = raw.get("content")
        if isinstance(content, list):
            texts = [c.get("text", "") for c in content if isinstance(c, dict) and c.get("type") == "text"]
            if texts:
                return "\n".join(texts)
        return content if content is not None else raw
