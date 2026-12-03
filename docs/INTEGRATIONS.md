# Integrations

Three ways to connect a system, in order of effort.

## 1. Files, which needs no code

Export to `data/samples/` and run `cxagent sync`. `accounts.json` in the canonical shape
loads accounts; markdown, text, HTML and CSV files load as knowledge. Name a file
`ACC-1001__anything.md` and it attaches to that account automatically.

This is the fastest route to a working agent on your own data, and it is how most people
should start.

## 2. MCP server, which needs configuration only

Add an entry to `config/mcp.json`:

```json
"your-server": {
  "transport": "http",
  "url": "${YOUR_MCP_URL}",
  "auth": {"type": "bearer", "token_env": "YOUR_MCP_TOKEN"},
  "enabled": true,
  "scopes": ["read"],
  "risk_class": "read_internal",
  "write_tools_require_approval": true
}
```

The client speaks the stateless 2026-07-28 revision (no handshake, `server/discover`, per
request protocol headers, `resultType` with multi round trip surfacing) and falls back to
the legacy `initialize` handshake when a server rejects the modern path.

Tools are risk classified automatically from their names when the server does not declare a
class, erring toward restriction. Anything matching `deny_tools_matching` is never callable.
All server output is treated as untrusted content.

## 3. A connector, which needs about 150 lines

```python
from cxagent.integrations.base import Connector, ConnectorCapabilities, canonical_account

class YourCRMConnector(Connector):
    kind = "crm"
    name = "your_crm"

    def test_connection(self):
        try:
            self._get("/ping")
            return True, "reachable"
        except Exception as e:
            return False, str(e)[:200]

    def capabilities(self):
        return ConnectorCapabilities(read=["accounts"], write=["notes"],
                                     supports_incremental_sync=True)

    def fetch_accounts(self):
        for row in self._paginate("/accounts"):
            yield canonical_account(row, self.config.get("field_map"))

    def write_note(self, account_id, note):
        return self._post(f"/accounts/{account_id}/notes", {"body": note})
```

Register it in `runtime.AgentRuntime._build_connectors`, add a block to
`config/integrations.yaml`, and the sync, governance and audit paths work without further
change.

### Rules for connector authors
- `test_connection` must be safe to call at any time and must never write.
- Return canonical shapes, never vendor shapes. The field map lives in configuration.
- Credentials come from `self._secret(env_name)`. Never read the environment directly, and
  never accept a literal secret from configuration.
- Honour `Retry-After` and rate limits. `util.http.request_json` already does.
- Every write declares a risk class so governance can gate it.
- Treat everything you return as untrusted. It came from outside.

## 4. Exposing this agent as an MCP server, the other direction

`cxagent mcp-serve` speaks MCP over stdio (JSON-RPC 2.0, `initialize` /
`tools/list` / `tools/call`), handing any MCP client the same 23 governed tools the
runtime uses internally. Every call still goes through `ToolRunner.run`: RBAC,
autonomy and audit apply exactly as they do to an internal agent call, so a tool the
active autonomy level will not auto execute comes back as `isError: true` with the
governance verdict, never a silent success.

```bash
cxagent mcp-serve
```

or in Docker, with stdin kept open so the protocol has somewhere to write:

```bash
docker build -f Dockerfile.mcp -t cxagent-mcp .
docker run -i cxagent-mcp
```

## The canonical account shape

`account_id`, `name`, `segment`, `industry`, `region`, `arr`, `currency`,
`contract_start_date`, `renewal_date`, `contract_status`, `payment_status`,
`lifecycle_stage`, `onboarding_status`, `licensed_seats`, `active_users_30d`,
`active_users_prev_30d`, `weekly_active_users`, `feature_adoption`, `success_criteria`,
`stakeholders`, `tickets`, `csat`, `nps`, `executive_sponsor_engaged`,
`renewal_conversation_started`, `owner`.

Every field is optional. Missing fields reduce health confidence rather than scoring zero,
so a partial integration is useful immediately and improves as you map more.

## Scope guidance
Request the narrowest scope that works. The pattern that matters most: ask for
`gmail.compose` rather than `gmail.send`, so the agent's drafts land in the human's drafts
folder and sending remains a human action in a familiar interface. Point database
connectors at a read replica with a read only role. Keep `write_requires_approval: true`.
