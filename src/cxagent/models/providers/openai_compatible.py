"""Adapter for any OpenAI compatible chat completions endpoint.

Covers OpenAI, Gemini's compatibility endpoint, Mistral, DeepSeek, Groq, Together,
OpenRouter, vLLM, LM Studio, Azure OpenAI through a gateway, and private deployments.
One adapter, many providers, which is the point.
"""
from __future__ import annotations

import json
import time
from typing import Any

from ...util.http import request_json
from ..base import Message, ModelProvider, ModelResponse, ToolCall, ToolSpec, Usage


class OpenAICompatibleProvider(ModelProvider):
    kind = "openai_compatible"

    def _headers(self) -> dict[str, str]:
        key = self._api_key()
        if not key and self.spec.get("api_key_env"):
            raise RuntimeError(f"{self.spec.get('api_key_env')} is not set")
        return {"Authorization": f"Bearer {key}"} if key else {}

    def complete(
        self,
        messages: list[Message],
        *,
        system: str | None = None,
        tools: list[ToolSpec] | None = None,
        model: str | None = None,
        max_tokens: int = 2000,
        temperature: float = 0.2,
        timeout: int = 90,
    ) -> ModelResponse:
        msgs = ([{"role": "system", "content": system}] if system else []) + [m.to_dict() for m in messages]
        payload: dict[str, Any] = {
            "model": model or self.spec.get("default"),
            "messages": msgs,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        if tools:
            payload["tools"] = [
                {
                    "type": "function",
                    "function": {"name": t.name, "description": t.description, "parameters": t.input_schema},
                }
                for t in tools
            ]
            payload["tool_choice"] = "auto"

        started = time.time()
        data = request_json(
            f"{self.base_url}/chat/completions", payload=payload, headers=self._headers(), timeout=timeout
        )
        latency = int((time.time() - started) * 1000)

        choice = (data.get("choices") or [{}])[0]
        msg = choice.get("message", {}) or {}
        calls: list[ToolCall] = []
        for tc in msg.get("tool_calls") or []:
            fn = tc.get("function", {})
            try:
                args = json.loads(fn.get("arguments") or "{}")
            except json.JSONDecodeError:
                args = {"_raw": fn.get("arguments")}
            calls.append(ToolCall(tc.get("id", ""), fn.get("name", ""), args))

        u = data.get("usage", {}) or {}
        return ModelResponse(
            text=msg.get("content") or "",
            model=data.get("model", payload["model"]),
            provider=self.name,
            tool_calls=calls,
            usage=Usage(u.get("prompt_tokens", 0), u.get("completion_tokens", 0)),
            stop_reason=choice.get("finish_reason"),
            raw=data,
            latency_ms=latency,
        )

    def embed(self, texts: list[str], model: str | None = None) -> list[list[float]]:
        if not self.spec.get("embeddings"):
            raise NotImplementedError(f"provider '{self.name}' has embeddings disabled")
        data = request_json(
            f"{self.base_url}/embeddings",
            payload={"model": model or self.spec.get("embedding_model"), "input": texts},
            headers=self._headers(),
            timeout=60,
        )
        return [item["embedding"] for item in sorted(data.get("data", []), key=lambda d: d.get("index", 0))]

    def health_check(self) -> tuple[bool, str]:
        try:
            data = request_json(f"{self.base_url}/models", method="GET", headers=self._headers(), timeout=20, max_retries=1)
            ids = [m.get("id") for m in data.get("data", [])]
            return True, f"{len(ids)} models: {', '.join(str(i) for i in ids[:6])}"
        except Exception as e:  # noqa: BLE001
            return False, str(e)[:200]
