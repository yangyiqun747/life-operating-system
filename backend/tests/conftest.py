"""
Shared fixtures for Hope Engine tests.

Provides:
  - `prompts_dir`: path to the real runtime prompts/ directory at the
    project root. Used by PersonaManager tests that exercise actual
    file loading.
  - `tmp_prompts_dir`: a temporary directory with sample persona files,
    for tests that need to control the file contents precisely.
  - `fake_persona_manager`: a PersonaManager pointed at tmp_prompts_dir.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from engine.persona.manager import PersonaManager


# Path to the real runtime prompts shipped with the project.
# This conftest lives at backend/tests/conftest.py, so:
#   parents[0] = backend/tests
#   parents[1] = backend
#   parents[2] = project root (Life Operating System)
_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_REAL_PROMPTS_DIR = _PROJECT_ROOT / "prompts"


@pytest.fixture
def prompts_dir() -> Path:
    """Path to the real project prompts/ directory."""
    return _REAL_PROMPTS_DIR


@pytest.fixture
def tmp_prompts_dir(tmp_path: Path) -> Path:
    """A temp directory with minimal identity.md + conversation_principles.md."""
    (tmp_path / "identity.md").write_text(
        "# Test Identity\n\n你是测试版 Hope。\n", encoding="utf-8"
    )
    (tmp_path / "conversation_principles.md").write_text(
        "# Test Principles\n\n先理解，再回应。\n", encoding="utf-8"
    )
    return tmp_path


@pytest.fixture
def fake_persona_manager(tmp_prompts_dir: Path) -> PersonaManager:
    """A PersonaManager pointed at the temp prompts directory."""
    return PersonaManager(prompts_dir=tmp_prompts_dir)
