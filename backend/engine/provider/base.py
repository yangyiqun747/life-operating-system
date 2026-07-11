"""
LLM Provider abstract interface.

This is the boundary between Hope Engine and any concrete LLM backend
(DeepSeek, OpenAI, Qwen, Mock, ...). Hope Engine only depends on this
interface — never on a specific provider implementation.

Design contract:
- Input: a list of chat messages [{"role", "content"}, ...].
- Output: a single generated string (the assistant's reply).
- Implementations may be async (network calls) — callers must await.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import List, Optional


class LLMProvider(ABC):
    """Abstract base class for all LLM providers.

    A provider turns a list of chat messages into a single assistant
    response. It knows nothing about Hope's persona, conversation
    history storage, or sessions — it is a pure text-in/text-out gateway.
    """

    @abstractmethod
    async def generate(
        self,
        messages: List[dict],
        *,
        max_tokens: int = 1024,
        temperature: float = 0.7,
        stop: Optional[List[str]] = None,
    ) -> str:
        """Generate a completion from chat messages.

        Args:
            messages: Ordered list of chat turns. Each item is a dict
                with keys:
                  - "role": one of "system" | "user" | "assistant"
                  - "content": the message text
                The first message is typically the system prompt built
                by PromptBuilder.
            max_tokens: Upper bound on the generated token count.
            temperature: Sampling temperature in [0.0, 2.0]. Higher is
                more creative; lower is more deterministic.
            stop: Optional list of strings that, if generated, end the
                response early.

        Returns:
            The generated assistant reply as a plain string.

        Raises:
            ProviderError: If the underlying backend fails (network,
                auth, rate limit, etc.). Implementations should raise
                a ProviderError subclass so the engine can handle it
                uniformly.
        """
        raise NotImplementedError


class ProviderError(Exception):
    """Base error for any LLM provider failure."""


class ProviderUnavailableError(ProviderError):
    """The provider could not be reached or returned a transport error."""


class ProviderAuthError(ProviderError):
    """Authentication with the provider failed (bad API key, etc.)."""


class ProviderResponseError(ProviderError):
    """The provider responded, but the response was malformed or empty."""
