"""
Tests for ResponseValidator.

Covers:
  - Valid responses pass.
  - Empty / None / non-string responses fail.
  - Too-short responses fail.
  - Too-long responses are truncated (not rejected).
  - Responses that leak provider meta (JSON role prefixes) fail.
  - is_safe() convenience wrapper.
  - Sanitization trims whitespace.
"""

from __future__ import annotations

import pytest

from engine.validator.response import ResponseValidator, ValidationResult


# ---------------------------------------------------------------------------
# Valid responses
# ---------------------------------------------------------------------------


def test_valid_response_passes():
    v = ResponseValidator()
    result = v.validate("我能感受到你最近承受了很多。")
    assert result.is_valid is True
    assert result.error is None
    assert result.sanitized == "我能感受到你最近承受了很多。"


def test_valid_response_with_whitespace_is_trimmed():
    v = ResponseValidator()
    # Use a string long enough to clear MIN_LENGTH after trimming.
    result = v.validate("  我能感受到你的疲惫  \n\n")
    assert result.is_valid is True
    assert result.sanitized == "我能感受到你的疲惫"


def test_all_mock_responses_pass_validation():
    """Every real MockProvider response must pass validation.

    This guards against the validator accidentally rejecting the
    Sprint 2 user-facing responses.
    """
    from engine.provider.mock import FALLBACK_RESPONSES, KEYWORD_RESPONSES

    v = ResponseValidator()
    for r in FALLBACK_RESPONSES:
        result = v.validate(r)
        assert result.is_valid, f"Fallback failed validation: {r!r} ({result.error})"

    for _, responses in KEYWORD_RESPONSES:
        for r in responses:
            result = v.validate(r)
            assert result.is_valid, f"Keyword response failed: {r!r} ({result.error})"


# ---------------------------------------------------------------------------
# Invalid responses
# ---------------------------------------------------------------------------


def test_empty_string_fails():
    v = ResponseValidator()
    result = v.validate("")
    assert result.is_valid is False
    assert "Empty" in (result.error or "")


def test_whitespace_only_fails():
    v = ResponseValidator()
    result = v.validate("   \n\t  ")
    assert result.is_valid is False


def test_none_fails():
    v = ResponseValidator()
    result = v.validate(None)  # type: ignore[arg-type]
    assert result.is_valid is False
    assert "non-string" in (result.error or "")


def test_non_string_fails():
    v = ResponseValidator()
    result = v.validate(12345)  # type: ignore[arg-type]
    assert result.is_valid is False


def test_too_short_fails():
    v = ResponseValidator()
    # MIN_LENGTH is 5.
    result = v.validate("ab")
    assert result.is_valid is False
    assert "shorter" in (result.error or "")


# ---------------------------------------------------------------------------
# Too-long responses (truncated, not rejected)
# ---------------------------------------------------------------------------


def test_too_long_response_is_truncated_not_rejected():
    v = ResponseValidator()
    long_text = "x" * (ResponseValidator.MAX_LENGTH + 100)
    result = v.validate(long_text)
    assert result.is_valid is False
    assert "longer" in (result.error or "")
    assert "truncated" in (result.error or "")
    # The sanitized version is the truncated text.
    assert len(result.sanitized) == ResponseValidator.MAX_LENGTH


def test_response_exactly_at_max_length_passes():
    v = ResponseValidator()
    exact = "y" * ResponseValidator.MAX_LENGTH
    result = v.validate(exact)
    assert result.is_valid is True


# ---------------------------------------------------------------------------
# Leaked provider meta
# ---------------------------------------------------------------------------


def test_leaked_json_role_prefix_fails():
    v = ResponseValidator()
    result = v.validate('{"role": "assistant", "content": "hi"}')
    assert result.is_valid is False
    assert "meta" in (result.error or "").lower()


def test_leaked_role_prefix_fails():
    v = ResponseValidator()
    result = v.validate("assistant: 你好呀")
    assert result.is_valid is False


def test_meta_check_only_triggers_at_start():
    """A meta-like substring in the middle of a real response is fine."""
    v = ResponseValidator()
    text = "我听到了。有时候人们会说 'assistant:' 这样的词，但那不重要。"
    result = v.validate(text)
    assert result.is_valid is True


# ---------------------------------------------------------------------------
# is_safe() convenience
# ---------------------------------------------------------------------------


def test_is_safe_true_for_valid():
    v = ResponseValidator()
    assert v.is_safe("正常的回复内容") is True


def test_is_safe_false_for_invalid():
    v = ResponseValidator()
    assert v.is_safe("") is False


# ---------------------------------------------------------------------------
# ValidationResult dataclass
# ---------------------------------------------------------------------------


def test_validation_result_is_frozen():
    r = ValidationResult(is_valid=True, error=None, sanitized="ok")
    with pytest.raises(Exception):
        r.is_valid = False  # type: ignore[misc]
