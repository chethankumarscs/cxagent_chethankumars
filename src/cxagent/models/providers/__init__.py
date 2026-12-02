from .anthropic import AnthropicProvider
from .echo import EchoProvider
from .ollama import OllamaProvider
from .openai_compatible import OpenAICompatibleProvider

KINDS = {
    "anthropic": AnthropicProvider,
    "openai_compatible": OpenAICompatibleProvider,
    "ollama": OllamaProvider,
    "echo": EchoProvider,
}

__all__ = ["KINDS", "AnthropicProvider", "OpenAICompatibleProvider", "OllamaProvider", "EchoProvider"]
