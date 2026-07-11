"""
Tests for PersonaManager.

Covers:
  - Loading identity.md and conversation_principles.md from disk.
  - load_full_persona() concatenates both with a separator.
  - Caching: repeated reads do not re-read from disk.
  - reload() drops the cache.
  - Missing files raise FileNotFoundError.
"""

from __future__ import annotations

import pytest

from engine.persona.manager import PersonaManager


# ---------------------------------------------------------------------------
# Loading from the real project prompts/ directory
# ---------------------------------------------------------------------------


def test_load_identity_returns_nonempty_string(prompts_dir):
    manager = PersonaManager(prompts_dir=prompts_dir)
    identity = manager.load_identity()
    assert isinstance(identity, str)
    assert len(identity) > 0
    # Sanity: the identity file should mention Hope's role.
    assert "Hope" in identity or "hope" in identity.lower() or "Reflective" in identity


def test_load_principles_returns_nonempty_string(prompts_dir):
    manager = PersonaManager(prompts_dir=prompts_dir)
    principles = manager.load_principles()
    assert isinstance(principles, str)
    assert len(principles) > 0
    # The L-E-A-R-N framework is the backbone of the principles doc.
    assert "L-E-A-R-N" in principles or "LEARN" in principles.upper()


def test_load_full_persona_contains_both_sections(prompts_dir):
    manager = PersonaManager(prompts_dir=prompts_dir)
    full = manager.load_full_persona()
    identity = manager.load_identity()
    principles = manager.load_principles()
    assert identity in full
    assert principles in full
    # The two sections are separated by a horizontal rule.
    assert "---" in full


# ---------------------------------------------------------------------------
# Caching behavior
# ---------------------------------------------------------------------------


def test_loading_is_cached(prompts_dir, monkeypatch):
    manager = PersonaManager(prompts_dir=prompts_dir)

    # First load reads from disk.
    call_count = {"n": 0}
    real_read_text = manager._prompts_dir.__class__.read_text

    def counting_read_text(self, *args, **kwargs):
        call_count["n"] += 1
        return real_read_text(self, *args, **kwargs)

    monkeypatch.setattr(manager._prompts_dir.__class__, "read_text", counting_read_text)

    first = manager.load_identity()
    second = manager.load_identity()

    assert first == second
    # Only the first call should have hit the disk.
    assert call_count["n"] == 1


def test_reload_drops_cache(prompts_dir, monkeypatch):
    manager = PersonaManager(prompts_dir=prompts_dir)

    call_count = {"n": 0}
    real_read_text = manager._prompts_dir.__class__.read_text

    def counting_read_text(self, *args, **kwargs):
        call_count["n"] += 1
        return real_read_text(self, *args, **kwargs)

    monkeypatch.setattr(manager._prompts_dir.__class__, "read_text", counting_read_text)

    manager.load_identity()
    manager.reload()
    manager.load_identity()

    # Reload should force a second disk read.
    assert call_count["n"] == 2


# ---------------------------------------------------------------------------
# Error handling
# ---------------------------------------------------------------------------


def test_missing_file_raises_filenotfounderror(tmp_path):
    manager = PersonaManager(prompts_dir=tmp_path)  # empty dir
    with pytest.raises(FileNotFoundError):
        manager.load_identity()


def test_missing_prompts_dir_raises_filenotfounderror(tmp_path):
    nonexistent = tmp_path / "does-not-exist"
    manager = PersonaManager(prompts_dir=nonexistent)
    with pytest.raises(FileNotFoundError):
        manager.load_principles()


# ---------------------------------------------------------------------------
# Using a temp directory (isolated from real project files)
# ---------------------------------------------------------------------------


def test_load_from_tmp_dir(tmp_prompts_dir):
    manager = PersonaManager(prompts_dir=tmp_prompts_dir)
    assert manager.load_identity() == "# Test Identity\n\n你是测试版 Hope。\n"
    assert manager.load_principles() == "# Test Principles\n\n先理解，再回应。\n"
