# Adapter: local models via Ollama

`kind: ollama`, implemented in `providers/ollama.py`. No API key, no egress, full data
residency. This is the recommended path for strict residency environments and for anyone
who wants zero marginal cost.

## Setup
```bash
ollama pull qwen2.5:14b        # general reasoning
ollama pull nomic-embed-text   # embeddings
```
The agent finds it at `http://localhost:11434`. Reachability is probed once per process
and cached, so a configured but stopped Ollama costs nothing in latency.

## Realistic expectations
- **7B to 8B**: classification, extraction, simple drafting. Not renewal analysis.
- **14B**: usable for most drafting and summarisation. Noticeably weaker at multi step
  reasoning over long evidence.
- **32B and above**: approaches usable for `reasoning_deep` on capable hardware.

Tool calling support varies by model and by Ollama version. Test before relying on it.

## The right pattern for mixed sensitivity
Route the `sensitive_local` task class to Ollama and everything else to a hosted provider.
That keeps regulated or confidential content on the premises while retaining frontier
quality for everything that does not need to stay local. Set `require_local: true` on that
task class so the router will never silently fall back to a hosted provider.
