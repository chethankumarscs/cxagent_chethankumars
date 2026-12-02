# Model portability

`AGENTS.md` is the contract. These adapters describe what changes per provider so the same
contract produces comparable behaviour everywhere.

## Adding a provider
1. Add an entry to `config/models.yaml` under `providers`.
2. If it speaks the OpenAI chat completions shape, set `kind: openai_compatible` and you
   are done. No code required. This covers most providers and all private gateways.
3. Otherwise add one file in `src/cxagent/models/providers/` implementing `ModelProvider`
   (`complete`, optionally `embed` and `health_check`) and register it in `providers/__init__.py`.
4. Add an adapter note here describing its quirks.
5. Run `cxagent doctor --models` to verify against the live endpoint.

## Capability matrix to fill in for any new provider

| Capability | Why it matters here |
|---|---|
| Tool / function calling | Required for agentic execution. Without it, the provider is drafting only. |
| Long context | QBR assembly and multi document reasoning need 100k or more comfortably. |
| Structured output | Reranking and extraction parse JSON. Models that will not stop producing prose need the heuristic fallback. |
| Prompt caching | Large cost saving, because the system contract is identical on every call. |
| Streaming | User experience only. Nothing depends on it. |
| Embeddings | If absent, route the `embedding` task to another provider. This is normal. |
| Data residency | Determines whether the provider may be used at all under `privacy.allowed_model_regions`. |

## Degradation ladder
The system is designed to lose capability gracefully rather than fail:

1. **Frontier model available**: full reasoning, LLM reranking, narrative synthesis.
2. **Mid tier only**: route `reasoning_deep` down, keep everything else.
3. **Small or local model only**: heuristic reranking, shorter synthesis, deterministic
   engines unchanged.
4. **No model at all**: deterministic engines, retrieval, governance and playbooks all
   still work. Answers are labelled as analysis without narrative.

Level 4 is a supported mode, not a failure. The structured judgement is the valuable part.

## Consumer subscriptions are not API access
A chat subscription, an in product assistant, or a companion bot feature generally cannot
be called programmatically. Do not assume otherwise and do not build on an undocumented
endpoint. If someone has only a consumer subscription, point them at the local Ollama path,
which costs nothing and keeps data on their machine.
