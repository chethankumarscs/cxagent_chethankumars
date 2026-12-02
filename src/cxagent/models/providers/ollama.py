"""Local model adapter for Ollama. No key, no egress, full data residency."""
from __future__ import annotations

import time
from typing import Any

from ...util.http import request_json
from ..base import Message, ModelProvider, ModelResponse, ToolCall, ToolSpec, Usage


class OllamaProvider(ModelProvider):
    kind = "ollama"

    def complete(
        self,
        messages: list[Message],
        *,
        system: str | None = None,
        tools: list[ToolSpec] | None = None,
        model: str | None = None,
        max_tokens: int = 2000,
        temperature: float = 0.2,
        timeout: int = 180,
    ) -> ModelResponse:
        msgs = ([{"role": "system", "content": system}] if system else []) + [m.to_dict() for m in messages]
        payload: dict[str, Any] = {
            "model": model or self.spec.get("default"),
            "messages": msgs,
            "stream": False,
            "options": {"temperature": temperature, "num_predict": max_tokens},
        }
        if tools:
            payload["tools"] = [
                {"type": "function", "function": {"name": t.name, "description": t.description, "parameters": t.input_schema}}
                for t in tools
            ]

        started = time.time()
        data = request_json(f"{self.base_url}/api/chat", payload=payload, timeout=timeout)
        latency = int((time.time() - started) * 1000)

        msg = data.get("message", {}) or {}
        calls = [
            ToolCall(f"call_{i}", tc.get("function", {}).get("name", ""), tc.get("function", {}).get("arguments", {}))
            for i, tc in enumerate(msg.get("tool_calls") or [])
        ]
        return ModelResponse(
            text=msg.get("content", ""),
            model=data.get("model", payload["model"]),
            provider=self.name,
            tool_calls=calls,
            usage=Usage(data.get("prompt_eval_count", 0), data.get("eval_count", 0)),
            stop_reason=data.get("done_reason"),
            raw=data,
            latency_ms=latency,
        )

    def embed(self, texts: list[str], model: str | None = None) -> list[list[float]]:
        out: list[list[float]] = []
        for t in texts:
            data = request_json(
                f"{self.base_url}/api/embeddings",
                payload={"model": model or self.spec.get("embedding_model"), "prompt": t},
                timeout=120,
            )
            out.append(data.get("embedding", []))
        return out

    def health_check(self) -> tuple[bool, str]:
        try:
            data = request_json(f"{self.base_url}/api/tags", method="GET", timeout=2, max_retries=0)
            names = [m.get("name") for m in data.get("models", [])]
            return True, f"{len(names)} local models: {', '.join(str(n) for n in names[:6])}"
        except Exception as e:  # noqa: BLE001
            return False, f"ollama not reachable at {self.base_url}: {str(e)[:120]}"
