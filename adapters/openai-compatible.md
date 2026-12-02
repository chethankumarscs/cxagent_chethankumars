# Adapter: OpenAI compatible

`kind: openai_compatible`, implemented in `providers/openai_compatible.py`. One adapter
covers OpenAI, Google Gemini's compatibility endpoint, Mistral, DeepSeek, Groq, Together,
OpenRouter, Fireworks, vLLM, LM Studio, Azure OpenAI through a gateway, and private
enterprise LLM gateways.

Configure `base_url`, `api_key_env`, `default` and `available`. Nothing else is required.

## Known differences to watch
- **Tool calling**: some providers accept function tools only on chat completions and not
  on their newer response APIs. The adapter targets `/chat/completions` for this reason.
- **`max_tokens` naming**: some providers have moved to `max_completion_tokens`. If calls
  fail with an unknown parameter error, that is usually the cause.
- **Strict JSON**: smaller models drift. The reranker already falls back to a heuristic
  when parsing fails, which is the pattern to copy for any new structured call.
- **Embeddings**: `/embeddings` with `model` and `input`. Set `embeddings: true` and
  `embedding_model` to enable.
- **Model identifiers move quickly.** Treat `models.yaml` as a snapshot with a verification
  date and run `cxagent doctor --models` rather than trusting the file.

## Enterprise gateways
Point `custom_openai_compatible.base_url` at the gateway, set the key env var, and set the
model to whatever virtual model name the gateway exposes. Everything else is unchanged.
