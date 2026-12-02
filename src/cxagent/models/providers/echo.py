"""Deterministic offline provider.

Purpose: the whole framework must be runnable, testable and demonstrable with no API
key, no network and no cost. Echo produces structured, predictable output derived from
the prompt, and hash based embeddings that behave sensibly for retrieval tests.

It is not intelligent. It exists so that CI, the test suite and the first run demo
exercise every code path end to end without a provider.
"""
from __future__ import annotations

import hashlib
import math
import re

from ..base import Message, ModelProvider, ModelResponse, ToolSpec, Usage

DIMS = 256


class EchoProvider(ModelProvider):
    kind = "echo"

    def complete(
        self,
        messages: list[Message],
        *,
        system: str | None = None,
        tools: list[ToolSpec] | None = None,
        model: str | None = None,
        max_tokens: int = 2000,
        temperature: float = 0.0,
        timeout: int = 10,
    ) -> ModelResponse:
        last = next((m.content for m in reversed(messages) if m.role == "user"), "")
        key_lines = [ln.strip() for ln in last.splitlines() if ln.strip()][:6]
        body = "\n".join(f"- {ln[:160]}" for ln in key_lines)
        text = (
            "[offline model] No language model is configured, so this is a deterministic "
            "stand in. Deterministic components (health scores, risk rules, retrieval, "
            "governance) ran normally and their output is real.\n\n"
            f"Input signal considered:\n{body}"
        )
        return ModelResponse(
            text=text,
            model=model or "echo-1",
            provider=self.name,
            usage=Usage(_approx_tokens(last), _approx_tokens(text)),
            stop_reason="stop",
            raw={"offline": True},
        )

    def embed(self, texts: list[str], model: str | None = None) -> list[list[float]]:
        return [_hash_embedding(t) for t in texts]

    def health_check(self) -> tuple[bool, str]:
        return True, "offline deterministic provider, always available"


def _approx_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def _hash_embedding(text: str, dims: int = DIMS) -> list[float]:
    """Hashed bag of words embedding.

    Deterministic, dependency free, and good enough that semantically overlapping
    text scores higher than unrelated text. Real deployments use a real embedding
    model. This keeps the offline path honest rather than fake.
    """
    vec = [0.0] * dims
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    for i, tok in enumerate(tokens):
        h = int(hashlib.md5(tok.encode()).hexdigest()[:8], 16)  # noqa: S324
        vec[h % dims] += 1.0
        if i + 1 < len(tokens):  # light bigram signal
            hb = int(hashlib.md5(f"{tok}_{tokens[i+1]}".encode()).hexdigest()[:8], 16)  # noqa: S324
            vec[hb % dims] += 0.5
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]
