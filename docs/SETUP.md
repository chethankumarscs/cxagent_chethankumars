# Setup

## Install

```bash
git clone <your-fork> && cd cx-agent-os
python -m venv .venv && source .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -e .
```

Python 3.10 or later. The core has one dependency, PyYAML. Optional extras:

```bash
pip install -e ".[api]"         # FastAPI and uvicorn for the HTTP server
pip install -e ".[documents]"   # PDF and DOCX ingestion
pip install -e ".[keyring]"     # OS keychain for credentials
pip install -e ".[all]"
```

## First run, with no credentials

```bash
cxagent sync        # loads the sample tenant: 3 fictional accounts and 4 documents
cxagent doctor      # what is configured, what is reachable
cxagent brief       # portfolio briefing
cxagent account ACC-1001
```

Everything above works offline. The health scores, risk signals, renewal forecasts and
retrieval are real. Only the narrative synthesis is unavailable without a model.

## Configure your agent

```bash
cxagent init
```

An interview that writes `config/agent.yaml`: your organisation, your role, your products,
segments, metrics, escalation policy and autonomy level. Edit the file directly afterwards.
`config/agent.example.yaml` documents every field.

## Connect a model

Copy `.env.example` to `.env` and set one key. The router uses whatever is available and
falls back automatically.

```bash
ANTHROPIC_API_KEY=sk-...        # or OPENAI_API_KEY, GEMINI_API_KEY, MISTRAL_API_KEY, ...
```

For a private gateway or any OpenAI compatible endpoint:

```bash
CUSTOM_LLM_BASE_URL=https://gateway.internal/v1
CUSTOM_LLM_API_KEY=...
CUSTOM_LLM_MODEL=your-model-name
```

For zero cost and full data residency:

```bash
curl -fsSL https://ollama.com/install.sh | sh
ollama pull qwen2.5:14b
ollama pull nomic-embed-text
```

Then verify. Model identifiers change often, so check rather than trust the config:

```bash
cxagent doctor
```

## Load your own data

**The fastest path.** Export accounts from any system to `data/samples/accounts.json`
matching the canonical shape (see `src/cxagent/integrations/base.py`), drop documents in
the same directory, and run `cxagent sync`.

**Ingest documents directly:**

```bash
cxagent ingest ./my-docs --account ACC-1001
```

Markdown, text, HTML, CSV and JSON work out of the box. PDF and DOCX need the `documents`
extra. Each document is classified, PII scanned, injection scanned, chunked with its
heading structure preserved, embedded and stored with provenance.

**Connect a system.** Edit `config/integrations.yaml`, set `enabled: true`, add the
credentials to `.env`, and run `cxagent doctor` to test. See `docs/INTEGRATIONS.md`.

## Run the API and the console

```bash
cxagent serve --port 8000
make ui                        # CK-CSOS Mission Control
make sim                       # the lifecycle simulator
```

Command Center and Mission Control work standalone from an embedded snapshot and upgrade
to live data when the API is running. The Simulator replays recorded governed runs, so it
needs nothing at all.

**Setting up on your own data: `docs/ONBOARDING.md`.**

## Verify

```bash
make check     # 100 tests plus 10 evaluation checks
```

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `agent.yaml not found` warning | Expected before `cxagent init`. The example config is used. |
| Answers labelled `[offline model]` | No model provider reachable. Run `cxagent doctor`. |
| `provider configured but not reachable` | Ollama is in the config but not running. Harmless. |
| Empty retrieval results | Run `cxagent sync` or `cxagent ingest`. Check the account filter. |
| `required secret 'X' is not set` | A connector is enabled without its credential. Add it to `.env`. |
| Approval required for everything | You are at `copilot`. Raise to `operator` in `config/agent.yaml` when ready. |
