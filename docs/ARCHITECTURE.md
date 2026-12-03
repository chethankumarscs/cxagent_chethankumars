# Architecture

## The shape of it

```
        request
           |
     Orchestrator ──────── AGENTS.md contract + tenant context
           |
        Planner ────────── playbook YAML, or model proposal validated against the registry
           |
      ToolRunner ───────── RBAC → autonomy → approval binding → execute → verify → audit
         /    \
   Tool registry   Integrations ── connectors, MCP client (2026-07-28)
       |
   MCP server ──────────── exposes the same registry over stdio JSON-RPC, same governance
       /    \
  Domain engines   RAG ──── chunk → embed → hybrid retrieve → rerank → cite → conflicts
  (deterministic)   |
       |          Memory ── working | episodic | semantic | procedural
       |
    Model router ──────── provider adapters, fallback, residency, budget
```

## Principles

**1. Models narrate, code decides.** Everything that produces a number used in a money
decision is Python with pinned tests. This makes scores reproducible, explainable and
arguable, and it means the system degrades to useful rather than to useless when no model
is available.

**2. Governance is a chokepoint, not a guideline.** Every side effecting action passes
through `AutonomyEngine.evaluate`. An action with no declared risk class is treated as high
risk. There is no path around it, including for model proposed plans.

**3. Isolation is structural.** `TenantGuard` refuses any query that does not filter on
tenant. Retrieval requires a tenant id. Isolation is a property of the code rather than a
hope about the prompt.

**4. Nothing provider specific escapes its boundary.** Provider code lives only in
`models/providers/`. Adding a provider is one config entry, or one file if it does not
speak the OpenAI shape.

**5. Degradation is designed.** Frontier model, mid tier, small local model, no model at
all. Each level loses capability and keeps correctness.

## Data flow for one question

1. **Resolve** the account from the question text or an explicit argument.
2. **Plan**: a matching playbook, or a model proposal whose every step is validated against
   the tool registry so an invented tool is dropped rather than attempted.
3. **Execute** each step through the runner. Read tools run; gated tools produce an
   approval request and the plan continues without them.
4. **Assemble** evidence. Retrieved passages are wrapped in `<untrusted_content>` with
   provenance. Deterministic engine output is labelled authoritative.
5. **Synthesise** with `AGENTS.md` as the system prompt and the evidence as the user turn.
6. **Verify** citations, surface conflicts, list pending approvals, record the episode.

## Retrieval

Hybrid by necessity. Account names, error codes, ticket ids and clause numbers are exactly
what dense retrieval blurs, so FTS5 lexical search runs alongside and the two rankings fuse
with reciprocal rank fusion, which avoids calibrating incomparable score scales.

Ranking then applies source authority (1 chat message to 5 signed contract) and recency
decay, with contracts exempted from decay because a signed agreement does not become less
authoritative with age. Reranking is a cheap model call with a deterministic heuristic
fallback.

Chunking preserves heading structure, because a retrieved clause that has lost
"MSA > Service Levels > Response Times" has lost most of its meaning.

## Memory

Four kinds with different write rules, because conflating them is how an agent ends up
repeating something a customer said once, in anger, as if it were policy.

Working is in session. Episodic is append only and automatic. Semantic requires an
approver and supersedes rather than overwrites, so history is queryable. Procedural changes
only through explicit playbook edits or an approved learning event. Consolidation proposes
facts from repeated episodic patterns and a human disposes.

## Storage

SQLite by default so the framework runs with zero infrastructure, with a Postgres
compatible schema in `db/schema.sql`. For production scale, swap `rag/store.py` for
pgvector: the interface is four methods.

## Extension points

| To add | Touch |
|---|---|
| A model provider | `config/models.yaml`, optionally one file in `models/providers/` |
| A tool | `tools/builtin.py`, declaring risk, scopes and reversibility |
| A connector | `integrations/`, subclass `Connector` |
| An MCP server | `config/mcp.json` |
| A playbook | one YAML file in `playbooks/` |
| Domain knowledge | one module in `knowledge/domains/` |
| A risk rule | one decorated function in `domain/risk.py` |
| A health dimension | `domain/health.py` plus its weight in `config/agent.yaml` |
