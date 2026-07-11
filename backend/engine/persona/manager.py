"""
Persona Manager.

Owns the loading and caching of Hope's persona definition (identity)
and conversation principles from the runtime `prompts/` directory.

Why this is a separate module:
    - Persona content is product-level configuration, not code. Keeping
      it on disk (as markdown) lets product/copy changes land without
      touching Python.
    - PromptBuilder depends only on PersonaManager, not on the file
      system — so tests can swap in a stub PersonaManager.
    - When persona versioning arrives (Sprint 4+), this is the single
      place that decides which version of identity.md to load.

Boundary:
    PersonaManager reads files only. It does not call the LLM, does
    not touch the database, and does not know about sessions.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional, Union

from config.settings import settings


class PersonaManager:
    """Loads and caches Hope's persona files from disk.

    Files are loaded lazily on first access and cached for the
    lifetime of the instance. Call `reload()` to drop the cache.
    """

    # Filenames inside the prompts directory.
    IDENTITY_FILENAME = "identity.md"
    PRINCIPLES_FILENAME = "conversation_principles.md"

    def __init__(
        self, prompts_dir: Optional[Union[str, Path]] = None
    ) -> None:
        self._prompts_dir = Path(prompts_dir) if prompts_dir else Path(settings.PROMPTS_DIR)
        self._cache: dict[str, str] = {}

    def load_identity(self) -> str:
        """Return Hope's core identity text (identity.md)."""
        return self._load(self.IDENTITY_FILENAME)

    def load_principles(self) -> str:
        """Return Hope's conversation principles (conversation_principles.md)."""
        return self._load(self.PRINCIPLES_FILENAME)

    def load_full_persona(self) -> str:
        """Return identity + principles concatenated as the system prompt body.

        The two sections are separated by a horizontal rule so the LLM
        sees them as distinct but related directives.
        """
        identity = self.load_identity()
        principles = self.load_principles()
        return f"{identity}\n\n---\n\n{principles}"

    def reload(self) -> None:
        """Drop the in-memory cache. Next load re-reads from disk."""
        self._cache.clear()

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _load(self, filename: str) -> str:
        if filename in self._cache:
            return self._cache[filename]

        path = self._prompts_dir / filename
        if not path.is_file():
            raise FileNotFoundError(
                f"Persona file not found: {path}. "
                f"Check PROMPTS_DIR (currently: {self._prompts_dir})."
            )
        content = path.read_text(encoding="utf-8")
        self._cache[filename] = content
        return content
