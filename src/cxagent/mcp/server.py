"""MCP server: exposes the built in tool registry over the Model Context Protocol.

Every call still goes through `ToolRunner.run`, so an external MCP client gets the
same RBAC, autonomy and audit guarantees as an internal agent call. A tool the
active autonomy level will not auto execute comes back as `isError: true` with the
governance verdict in the text, never a silent success.

Speaks the standard `initialize` / `notifications/initialized` lifecycle over
stdio, newline delimited JSON-RPC 2.0, matching the wire format this project's own
MCP client (`integrations/mcp_client.py`) already produces and parses.
"""
from __future__ import annotations

import json
import sys
from typing import Any

from ..util.log import get_logger

log = get_logger("mcp.server")

PROTOCOL_VERSION = "2025-06-18"
SERVER_INFO = {"name": "cx-agent-os", "version": "1.1.0"}

_PARSE_ERROR = -32700
_INVALID_REQUEST = -32600
_METHOD_NOT_FOUND = -32601
_INTERNAL_ERROR = -32603


def dispatch(rt, request: dict[str, Any]) -> dict[str, Any] | None:
    """Handle one JSON-RPC request against a runtime. Returns None for notifications."""
    if not isinstance(request, dict):
        return _error(None, _INVALID_REQUEST, "request must be a JSON object")

    req_id = request.get("id")
    method = request.get("method")
    params = request.get("params") or {}

    if not method:
        return _error(req_id, _INVALID_REQUEST, "request has no method") if req_id is not None else None

    try:
        if method == "initialize":
            return _result(req_id, {
                "protocolVersion": params.get("protocolVersion", PROTOCOL_VERSION),
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
            })
        if method == "notifications/initialized":
            return None
        if method == "ping":
            return _result(req_id, {})
        if method == "tools/list":
            return _result(req_id, {"tools": _tool_list(rt)})
        if method == "tools/call":
            return _result(req_id, _call_tool(rt, params))
        return _error(req_id, _METHOD_NOT_FOUND, f"method not found: {method}") if req_id is not None else None
    except Exception as e:  # noqa: BLE001
        log.error("mcp dispatch error for %s: %s", method, str(e)[:300])
        return _error(req_id, _INTERNAL_ERROR, str(e)[:300]) if req_id is not None else None


def _tool_list(rt) -> list[dict[str, Any]]:
    tools = []
    for name in rt.tools.names():
        t = rt.tools.get(name)
        tools.append({
            "name": name,
            "description": t.description,
            "inputSchema": t.input_schema,
            "annotations": {
                "title": name.replace("_", " ").title(),
                "readOnlyHint": t.risk == "read_internal",
                "destructiveHint": not t.reversible,
                "idempotentHint": t.idempotent,
                # None of our tools browse the open web or reach an arbitrary, unbounded set of
                # external entities: every write lands on this tenant's own known accounts,
                # opportunities or configured connectors.
                "openWorldHint": False,
            },
        })
    return tools


def _call_tool(rt, params: dict[str, Any]) -> dict[str, Any]:
    from ..execution.runner import ToolRunner

    name = params.get("name")
    arguments = params.get("arguments") or {}
    if not name:
        return {"content": [{"type": "text", "text": "'name' is required"}], "isError": True}

    record = ToolRunner(rt).run(name, arguments)

    if record.ok:
        text = json.dumps(record.result.data, default=str)
        return {"content": [{"type": "text", "text": text}], "isError": False}

    if record.verdict == "needs_approval":
        text = (
            f"Action requires human approval under the current autonomy level "
            f"(approval_id={record.approval_id}): {record.error}"
        )
    elif record.verdict == "denied":
        text = f"Action denied by governance: {record.error}"
    else:
        text = record.error or "tool execution failed"
    return {"content": [{"type": "text", "text": text}], "isError": True}


def _result(req_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _error(req_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def serve_stdio(rt) -> None:
    """Blocking stdio loop. One JSON-RPC message per line, in and out."""
    log.info("serving MCP over stdio (protocol %s)", PROTOCOL_VERSION)
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
        except json.JSONDecodeError:
            _write(_error(None, _PARSE_ERROR, "invalid JSON"))
            continue
        response = dispatch(rt, request)
        if response is not None:
            _write(response)


def _write(message: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(message, default=str) + "\n")
    sys.stdout.flush()
