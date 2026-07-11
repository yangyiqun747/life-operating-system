"""LLM Provider package — abstract interface and concrete providers.

Concrete providers (MockProvider, DeepSeekProvider) are imported
directly from their modules — e.g.
``from engine.provider.deepseek import DeepSeekProvider`` — so that
optional dependencies (httpx for DeepSeek) are only loaded when the
corresponding provider is actually selected.
"""

from engine.provider.base import LLMProvider

__all__ = ["LLMProvider"]
