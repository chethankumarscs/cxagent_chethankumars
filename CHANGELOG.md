# Changelog

All notable changes to this project are documented here.
Format loosely follows Keep a Changelog. Versioning is semantic.

## [Unreleased]

### Added
- **MCP server** (`cxagent mcp-serve`, `src/cxagent/mcp/`): exposes the built in tool
  registry over stdio JSON-RPC 2.0 (`initialize`, `tools/list`, `tools/call`), so any MCP
  client gets the same 23 governed tools the runtime uses internally. Every call still
  goes through `ToolRunner.run` — RBAC, autonomy and audit apply exactly as they do to an
  internal agent call. `Dockerfile.mcp` packages it standalone.

### Improved
- **Tool definition quality**: every one of the 23 built-in tools now has 100% parameter
  description coverage (was 0%), richer descriptions covering side effects, write
  semantics and when to use one tool over a similarly named one (e.g. `update_crm_note`
  vs `propose_fact`, `draft_email` vs `send_email`). The MCP server now also emits
  `readOnlyHint`, `destructiveHint`, `idempotentHint` and `openWorldHint` tool
  annotations, derived from each tool's existing governance metadata.

## [1.1.0]

### Added
- **Full lifecycle coverage, pre-sales to retention.** Twelve stages across three phases:
  deal, delivery, growth.
- **Pre-sales qualification engine** (`domain/presales.py`): deterministic scoring across
  eight qualification dimensions, win probability, and downstream delivery warnings that
  bridge the gap between what a deal promised and what delivery inherits.
- **Six pre-sales tools**: `score_opportunity`, `build_discovery_agenda`,
  `design_solution_outline`, `list_opportunities`, `prepare_handover`, plus
  `request_commercial_concession` for dual control demonstrations.
- **Ten industry packs** (`knowledge/industries.md`): SaaS, financial services, healthcare,
  retail, manufacturing, telecom, logistics, education, public sector, professional
  services. Overlays, not replacements.
- **Knowledge module 17**: pre-sales and deal making.
- **Three playbooks**: discovery and qualification, solution and POC, support triage.
- **Two agent definitions**: pre-sales architect, deal desk.
- **Three reference interfaces**: CK-CSOS Command Center, CK-CSOS Mission Control, and the
  Lifecycle Simulator, all with a shared canvas visual engine and boot sequence.
- `docs/ONBOARDING.md`: three routes to a working agent on your own data.
- Multi-industry sample tenant: six accounts and six open deals across six industries.

### Fixed
- **Approval binding had two owners.** `send_email` re-verified its own approval while the
  runner also verified it, and the two disagreed on payload shape, silently blocking
  approved sends. One owner now, with a regression test.
- **Agent principal lacked `commercial:read`**, so renewal forecasting was denied by RBAC.
- **Health trend zeroed on every sync.** `record_health` set `previous_score` to the score
  just taken, so every account read as flat. It now uses the prior snapshot.
- **Conflict detection was blind to heading context**, missing a notice period
  contradiction across two documents.
- **Termination notice was treated as incremental** rather than categorical in the renewal
  forecast, so positive signals could offset a customer who had formally served notice.
- **VP level sponsors counted as no executive sponsor**, producing a false positive on well
  covered accounts.

## [1.0.0]

Initial release: model abstraction across four provider families, hybrid RAG with citation
verification and conflict detection, four memory types, five deterministic domain engines,
governance with four autonomy levels and hash chained audit, MCP client for the 2026-07-28
revision, HTTP API, evaluation harness and 99 tests.
