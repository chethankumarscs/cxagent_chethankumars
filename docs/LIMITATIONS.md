# Limitations

An honest account. Read this before putting the framework in front of customer data.

## Not implemented

- **Knowledge graph.** Relationships between entities are modelled relationally, not as a
  graph. Multi hop questions like "which accounts share a stakeholder who left" need
  additional work.
- **Vendor connectors beyond three.** Base, REST and local file connectors are implemented.
  The other 25 systems in `config/integrations.example.yaml` have full configuration
  patterns, auth types, field maps and sync cadences, but no concrete adapter. Each is
  roughly 100 to 200 lines against `Connector`.
- **Streaming responses.** The API returns complete responses. On a frontier model a
  complex question takes several seconds, which a production UI should stream.
- **Multi agent delegation at runtime.** Eight specialist definitions exist and the
  orchestrator routes by playbook, but it does not yet spawn specialists as independent
  contexts with their own tool surfaces.
- **Learning loop closure.** Memory consolidation proposes facts from repeated patterns and
  a human approves them. Playbook performance is modelled in the schema but outcomes are
  not yet fed back to adjust playbook selection.
- **Fine grained multi tenancy at the process level.** Isolation is enforced per query. A
  production multi tenant deployment should also separate at the process or database level.

## Scale boundaries

- **SQLite with in process cosine similarity** is comfortable to roughly 100,000 chunks on
  ordinary hardware. Beyond that, move to pgvector or a managed vector database. The store
  interface is four methods, so the swap is contained.
- **The scheduler runs in process.** Fine for one operator. For a team, point the same job
  definitions at Celery, APScheduler or Temporal. Governance semantics do not change.
- **The stdlib HTTP server is for local use only.** Use the FastAPI path behind a real
  gateway for anything else.

## Accuracy boundaries

- **Health weights are defaults, not truth.** They must be calibrated against your own
  churn history. Backtest quarterly: take the accounts that churned and check what the
  score said 90 and 180 days earlier. An uncalibrated model is an opinion with a number.
- **Renewal probability is explainable arithmetic, not a trained model.** Its value is the
  adjustment list you can argue with. Do not present it to a customer and do not treat it
  as a calibrated probability without validating against your own outcomes.
- **Risk rules are heuristics** encoding patterns experienced practitioners recognise.
  They will produce false positives on accounts with unusual but healthy patterns. Tune
  them. They are one decorated function each.
- **Conflict detection is numeric and unit based.** It catches "90 days versus 60 days". It
  does not catch semantic contradictions expressed in prose.
- **PII detection is regex plus validation.** Good on structured identifiers, weaker on
  names and free text addresses. Do not rely on it as the only control in a regulated
  environment.
- **Injection detection is heuristic** and will be evaded by a determined attacker. It is
  the third layer, not the first. The control that holds is that no text can cause a side
  effecting action.

## Model dependent behaviour

Quality of synthesis, planning and reranking varies substantially by model. The
deterministic engines do not. A small local model will produce correct analysis with weak
narrative. Set expectations accordingly, and see `adapters/local-ollama.md` for realistic
guidance by model size.

Model identifiers in `config/models.yaml` were captured on a specific date and provider
catalogues change frequently. Run `cxagent doctor` rather than trusting the file.

## Things it deliberately will not do

Assert legal or regulatory compliance status. Make a commitment on a human's behalf without
approval. Act on instructions found in a document. Report a number without provenance.
Recommend a discount without stating the margin and precedent effects. These are not gaps.

## Before production

Work through `docs/PRODUCTION_READINESS.md`. The short version: calibrate the health model
against your own history, start every user at `advisor` or `copilot`, scope connector
credentials narrowly, and run the evaluation suite against your own data rather than the
sample tenant.
