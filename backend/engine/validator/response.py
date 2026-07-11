"""
Response Validator.

Inspects the raw text returned by an LLM provider and decides whether
it is safe / well-formed enough to send back to the user.

Why this is a separate module:
    - The provider boundary returns *raw* text. Validation is a product
      concern (Hope should never send empty / huge / leaked-meta
      responses), so it belongs in the engine, not in the provider.
    - When stricter checks arrive (Sprint 4+ — refusal detection,
      PII scrubbing, tone classification), this is the single place to
      add them.

Boundary:
    ResponseValidator is stateless and pure. It does not call the
    provider, does not write to the DB, and does not know about
    sessions.

Current checks (Sprint 2 — deliberately minimal):
    - Non-empty after stripping whitespace.
    - Length within [MIN_LENGTH, MAX_LENGTH].
    - No obviously leaked provider meta (e.g. a literal "role:" JSON
      fragment) — defensive only, since MockProvider never produces
      this, but real providers might.

The validator never raises on a bad response; it returns a
ValidationResult so the engine can decide on a fallback strategy.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class ValidationResult:
    """Outcome of validating a single response.

    Attributes:
        is_valid: True if the response may be sent to the user as-is.
        error: None if valid; otherwise a short human-readable reason
            (kept internal — not shown to the end user).
        sanitized: The sanitized response text. May differ from the
            input (e.g. trimmed, truncated). Always present, even when
            invalid — the engine uses it as a best-effort fallback.
    """
    is_valid: bool
    error: Optional[str]
    sanitized: str


class ResponseValidator:
    """Validates LLM responses before they reach the user."""

    # Sprint 2 limits. Tuned to catch obvious provider failures without
    # rejecting any of the existing MockProvider responses (the longest
    # mock response is well under 200 chars).
    MIN_LENGTH: int = 5
    MAX_LENGTH: int = 4000

    # Substrings that, if present at the start of a response, strongly
    # suggest the provider leaked JSON/meta formatting into the text.
    _LEAKED_META_PREFIXES: tuple[str, ...] = (
        '{"role"',
        '{"content"',
        "role: assistant",
        "assistant:",
    )

    def validate(self, response: str) -> ValidationResult:
        """Validate `response` and return a ValidationResult.

        This never raises. If `response` is not a str (defensive — a
        misbehaving provider could return None), it is treated as
        invalid.
        """
        if not isinstance(response, str):
            return ValidationResult(
                is_valid=False,
                error="Provider returned non-string response",
                sanitized="",
            )

        sanitized = response.strip()

        if not sanitized:
            return ValidationResult(
                is_valid=False,
                error="Empty response after strip",
                sanitized="",
            )

        if len(sanitized) < self.MIN_LENGTH:
            # Too short to be a usable reply — do not salvage.
            return ValidationResult(
                is_valid=False,
                error=f"Response shorter than {self.MIN_LENGTH} chars",
                sanitized="",
            )

        if len(sanitized) > self.MAX_LENGTH:
            # Truncate rather than reject outright — a too-long reply
            # is still usable, and rejecting would surprise the user.
            sanitized = sanitized[: self.MAX_LENGTH]
            return ValidationResult(
                is_valid=False,
                error=f"Response longer than {self.MAX_LENGTH} chars (truncated)",
                sanitized=sanitized,
            )

        lowered = sanitized.lower()
        for prefix in self._LEAKED_META_PREFIXES:
            if lowered.startswith(prefix):
                # Leaked provider meta is not safe to send — do not salvage.
                return ValidationResult(
                    is_valid=False,
                    error=f"Response appears to leak provider meta: '{prefix}...'",
                    sanitized="",
                )

        return ValidationResult(is_valid=True, error=None, sanitized=sanitized)

    def is_safe(self, response: str) -> bool:
        """Convenience: True iff `validate(response).is_valid`."""
        return self.validate(response).is_valid
