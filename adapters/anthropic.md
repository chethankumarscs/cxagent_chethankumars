# Adapter: Anthropic

`kind: anthropic`, implemented in `providers/anthropic.py`.

- Endpoint `/v1/messages`. System prompt is a **top level `system` parameter**, not a
  message with role system. The adapter handles this.
- Header `anthropic-version` is required.
- Tool use returns `content` blocks of type `tool_use` with an `input` object.
- Strong instruction following on the output contract in `AGENTS.md`, so the structured
  answer format generally needs no reinforcement.
- Prompt caching is worth enabling for the system contract, which is identical on every
  call and is a large share of input tokens.
- No embeddings endpoint. Route the `embedding` task to another provider. This is expected
  and already configured in `models.yaml`.

Model classes as configured: `claude-opus-5-5` frontier, `claude-sonnet-5-5` balanced
default, `claude-haiku-5-5` fast for classification, extraction and reranking.
