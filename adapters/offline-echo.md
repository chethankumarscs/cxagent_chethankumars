# Adapter: offline deterministic provider

`kind: echo`, implemented in `providers/echo.py`. No network, no key, no cost.

## Purpose
The framework must be runnable, testable and demonstrable with nothing configured. This
provider makes every code path exercisable in CI and lets a new user see real output on
first run before deciding on a model provider.

It produces a deterministic stand in for narrative text, and hashed bag of words
embeddings that behave sensibly for retrieval: semantically overlapping text scores higher
than unrelated text. It is not intelligent and never claims to be. Output is explicitly
labelled as offline so nobody mistakes it for analysis.

## What still works with no model
Retrieval, hybrid ranking, conflict detection, citation verification, all five
deterministic domain engines, governance, approvals, audit, memory, playbooks and the
heuristic planner. This is most of the value.

## What does not
Narrative synthesis, model based reranking, and model generated plans for novel requests.
The heuristic planner covers common requests without a model.
