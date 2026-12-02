"""Anthropic Messages API adapter."""
from __future__ import annotations

import time
from typing import Any

from ...util.http import request_json
from ..base import Message, ModelProvider, ModelResponse, ToolCall, ToolSpec, Usage


class AnthropicProvider(ModelProvider):
    kind = "anthropic"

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
        key = self._api_key()
        if not key:
            raise RuntimeError(f"{self.spec.get('api_key_env')} is not set")

        payload: dict[str, Any] = {
            "model": model or self.spec.get("default"),
            "max_tokens": max_tokens,
            "temperature": temperature,
            "messages": [m.to_dict() for m in messages if m.role in ("user", "assistant")],
        }
        if system:
            payload["system"] = system
        if tools:
            payload["tools"] = [
                {"name": t.name, "description": t.description, "input_schema": t.input_schema}
                for t in tools
            ]

        started = time.time()
        data = request_json(
            f"{self.base_url}/v1/messages",
            payload=payload,
            headers={
                "x-api-key": key,
                "anthropic-version": self.spec.get("api_version", "2023-06-01"),
            },
            timeout=timeout,
        )
        latency = int((time.time() - started) * 1000)

        text_parts: list[str] = []
        calls: list[ToolCall] = []
        for block in data.get("content", []):
            if block.get("type") == "text":
                text_parts.append(block.get("text", ""))
            elif block.get("type") == "tool_use":
                calls.append(ToolCall(block.get("id", ""), block.get("name", ""), block.get("input", {})))

        u = data.get("usage", {})
        return ModelResponse(
            text="".join(text_parts),
            model=data.get("model", payload["model"]),
            provider=self.name,
            tool_calls=calls,
            usage=Usage(u.get("input_tokens", 0), u.get("output_tokens", 0)),
            stop_reason=data.get("stop_reason"),
            raw=data,
            latency_ms=latency,
        )

    def health_check(self) -> tuple[bool, str]:
        key = self._api_key()
        if not key:
            return False, f"{self.spec.get('api_key_env')} not set"
        try:
            data = request_json(
                f"{self.base_url}/v1/models",
                method="GET",
                headers={"x-api-key": key, "anthropic-version": self.spec.get("api_version", "2023-06-01")},
                timeout=20,
                max_retries=1,
            )
            ids = [m.get("id") for m in data.get("data", [])]
            return True, f"{len(ids)} models: {', '.join(ids[:6])}"
        except Exception as e:  # noqa: BLE001
            return False, str(e)[:200]
