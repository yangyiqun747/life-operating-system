"""
Top-level pytest conftest for the backend.

Ensures the backend/ directory is on sys.path so that absolute imports
like `from engine.persona.manager import PersonaManager` resolve when
pytest is invoked from the backend/ directory.
"""

import sys
from pathlib import Path

# backend/ is the parent of the tests/ directory that contains this
# conftest's sibling tests. Insert at front so our modules win.
_BACKEND_DIR = Path(__file__).resolve().parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))
