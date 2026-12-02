# Agent definitions

Each file defines one specialist agent: its remit, the tools it may use, the model class
it should route to, and the guardrails specific to its role. The orchestrator delegates to
these for multi-agent work, or you can run a single generalist agent by loading only
`orchestrator.yaml`.

Single agent is the right default. Add specialists when one agent's context or tool
surface becomes too broad to reason over, not before.
