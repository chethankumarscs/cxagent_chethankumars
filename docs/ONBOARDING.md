# Get your agent working in 30 minutes

Three routes, in order of effort. Most people should start with route one and add
connectors later. Every route gives you a working agent at the end.

---

## Route 1: upload your data, no credentials, no integration

The fastest path. Export what you already have and drop it in a folder.

```bash
pip install -e .
cp -r data/samples data/mine        # start from the shape that works
cxagent sync
cxagent brief
```

### What to export, and from where

| File | What it holds | Export it from |
|---|---|---|
| `accounts.json` | Customers: contract, usage, people, tickets, outcomes | CRM account export plus a usage report |
| `opportunities.json` | Open deals and their qualification state | CRM opportunity export |
| `*.md` / `*.txt` / `*.html` | Contracts, QBR notes, meeting notes, runbooks, escalation records | Drive, Notion, Confluence, SharePoint, email |
| `*.csv` | Usage, ticket exports, survey results | Product analytics, support desk, survey tool |

Name a document `ACC-1001__anything.md` and it attaches to that account automatically.

### The minimum that produces something useful

Every field is optional. Missing fields reduce the confidence score rather than scoring
zero, so a partial export works on day one and improves as you add more. If you only have
ten minutes, these seven fields per account already generate real health scores, risk
signals and renewal forecasts:

```json
{
  "account_id": "ACC-1001",
  "name": "Northwind Health Group",
  "industry": "healthcare",
  "arr": 240000,
  "renewal_date": "2027-02-15",
  "licensed_seats": 400,
  "active_users_30d": 168
}
```

Add `active_users_prev_30d` and you get trend. Add `stakeholders` and you get the
relationship map. Add `success_criteria` with **baselines** and you get value proof, which
is the hardest thing to reconstruct later and the most valuable thing to have.

### Ingest your documents

```bash
cxagent ingest ./my-contracts --account ACC-1001
cxagent ingest ./company-handbook
```

Markdown, text, HTML, CSV and JSON work out of the box. PDF and DOCX need
`pip install -e ".[documents]"`. Each document is classified, PII scanned, injection
scanned, chunked with its heading structure intact, and stored with provenance so every
answer can cite it.

---

## Route 2: connect the tools you already use

Edit `config/integrations.yaml`, set `enabled: true` on what you use, put the credentials
in `.env`, and run `cxagent doctor` to test.

### Supported out of the box, by category

| Category | Systems |
|---|---|
| CRM | Salesforce, HubSpot, Zoho, Dynamics 365 |
| Customer Success | Gainsight, ChurnZero, Vitally, Planhat |
| Support | Zendesk, Intercom, Freshdesk, ServiceNow |
| Communication | Slack, Microsoft Teams, Gmail, Outlook |
| Meetings | Zoom, Google Meet |
| Documentation | Notion, Confluence, SharePoint, Google Drive |
| Project | Jira, Asana, Linear, Monday.com |
| Product analytics | Mixpanel, Amplitude, Pendo |
| Billing | Stripe, Chargebee, Paddle (read only) |
| Data | Any warehouse via DSN, any REST API, local files |

Each has a configuration block with its auth type, field map and sync cadence already
written. Three have concrete adapters shipped (local files, generic REST, MCP). The rest
have the full pattern and need roughly 150 lines each, documented in `docs/INTEGRATIONS.md`.

### Minimum viable connection: just your CRM

```yaml
# config/integrations.yaml
connectors:
  salesforce:
    enabled: true
    auth: {type: oauth2, client_id_env: SF_CLIENT_ID, client_secret_env: SF_CLIENT_SECRET, refresh_token_env: SF_REFRESH_TOKEN}
    field_map:
      account.arr: Annual_Recurring_Revenue__c
      account.renewal_date: Renewal_Date__c
      account.segment: Customer_Segment__c
```

The field map is the only part that needs thought. Everything else is standard.

### Or connect an MCP server, which needs no code at all

```json
// config/mcp.json
"your-server": {
  "transport": "http",
  "url": "${YOUR_MCP_URL}",
  "auth": {"type": "bearer", "token_env": "YOUR_MCP_TOKEN"},
  "enabled": true,
  "scopes": ["read"],
  "risk_class": "read_internal"
}
```

The client speaks the stateless 2026-07-28 revision with legacy fallback, classifies each
tool's risk automatically, and treats all server output as untrusted content.

### Scope guidance that matters
Ask for the narrowest scope that works. The one that saves the most grief: request
`gmail.compose` rather than `gmail.send`, so drafts land in your own drafts folder and
sending stays a human action in a familiar interface. Point database connectors at a read
replica with a read only role. Keep `write_requires_approval: true`.

---

## Route 3: connect a model

Optional. The deterministic engines, retrieval, playbooks and governance all work with no
model at all. A model adds narrative synthesis and planning for novel requests.

```bash
cp .env.example .env
# then set exactly one of these
ANTHROPIC_API_KEY=...
OPENAI_API_KEY=...
GEMINI_API_KEY=...
MISTRAL_API_KEY=...
```

For a private gateway or any OpenAI compatible endpoint:

```bash
CUSTOM_LLM_BASE_URL=https://gateway.internal/v1
CUSTOM_LLM_API_KEY=...
CUSTOM_LLM_MODEL=your-model-name
```

For zero cost with full data residency, which is the right answer in regulated
environments:

```bash
curl -fsSL https://ollama.com/install.sh | sh
ollama pull qwen2.5:14b && ollama pull nomic-embed-text
```

A consumer chat subscription is **not** API access and cannot be used here. If that is all
you have, use the Ollama path.

---

## Tell the agent about your business

```bash
cxagent init
```

An interview that writes `config/agent.yaml`: your organisation, role, products, segments,
metrics, escalation policy and autonomy level. Takes about five minutes. Edit the file
directly afterwards, every field is documented in `config/agent.example.yaml`.

The three settings that change the most:

```yaml
agent:
  autonomy_level: copilot     # advisor | copilot | operator | autopilot
metrics:
  health_weights:             # must sum to 1.0, tune to what your business cares about
    product_usage: 0.30
    outcome_attainment: 0.20
    relationship_strength: 0.20
    support_experience: 0.15
    commercial_signals: 0.15
customers:
  segments: [...]             # your real segments, not the examples
```

---

## Verify, then use it

```bash
cxagent doctor      # what is configured, what is reachable
make check          # 100 tests plus 10 evaluation checks
cxagent brief       # your first portfolio briefing
cxagent serve       # API on :8000, then open web/mission-control.html
```

---

## The 30 minute checklist

- [ ] Installed, `cxagent sync` runs on the sample data
- [ ] Your accounts exported to `data/mine/accounts.json` with at least the seven fields
- [ ] Your open deals exported to `opportunities.json` with a qualification block
- [ ] Ten documents ingested, and a spot check of three retrievals returns the right source
- [ ] `cxagent init` run, segments and health weights match your business
- [ ] One connector or one model configured, `cxagent doctor` green
- [ ] Autonomy left at `copilot` until you have read `config/autonomy.yaml` end to end

## What to do in week two

Calibrate. Take the accounts that actually churned last year and check what the health
model says about them 90 and 180 days before they left. If it did not flag them, change the
weights. An uncalibrated health model is an opinion with a number attached, and the whole
point of this framework is that the numbers can be argued with.
