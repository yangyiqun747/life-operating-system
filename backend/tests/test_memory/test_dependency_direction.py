"""Dependency Direction Tests — Sprint 5.2 PR-3.

CI guard tests that verify:
  - retriever.py imports no forbidden modules
  - agent.py imports only permitted layers
  - No Prompt Builder imports
  - No Hope Engine imports
  - No evaluation imports
  - No API imports
  - No frontend imports

These tests ensure architectural boundaries are preserved.
"""

import ast
import os

FORBIDDEN_MODULES = [
    "api",
    "frontend",
    "evaluation",
    "engine.hope",
    "engine.prompt",
    "engine.evaluation",
]

PERMITTED_AGENT_MODULES = [
    "engine.memory",
    "services.memory_service",
]


def _get_imports(filepath):
    """Extract all import statements from a Python file."""
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()
    
    tree = ast.parse(content)
    imports = []
    
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                imports.append(node.module)
    
    return imports


def _get_file_path(relative_path):
    """Get absolute file path from relative path."""
    return os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
        relative_path,
    )


class TestRetrieverDependencyDirection:
    """Verify retriever.py imports no forbidden modules."""

    def test_retriever_has_no_forbidden_imports(self):
        """retriever.py must not import from Prompt Builder, Hope Engine, API, or evaluation."""
        filepath = _get_file_path("engine/memory/retriever.py")
        imports = _get_imports(filepath)
        
        forbidden_found = [imp for imp in imports if any(f in imp for f in FORBIDDEN_MODULES)]
        
        assert not forbidden_found, (
            f"retriever.py contains forbidden imports: {forbidden_found}. "
            f"Forbidden modules: {FORBIDDEN_MODULES}"
        )

    def test_retriever_only_imports_permitted_modules(self):
        """retriever.py should only import from engine.memory, db.models, and standard library."""
        filepath = _get_file_path("engine/memory/retriever.py")
        imports = _get_imports(filepath)
        
        permitted_prefixes = [
            "engine.memory",
            "db.models",
            "dataclasses",
            "datetime",
            "typing",
            "__future__",
            "jieba",
        ]
        
        non_standard_imports = [
            imp for imp in imports 
            if not any(imp.startswith(p) for p in permitted_prefixes)
        ]
        
        assert not non_standard_imports, (
            f"retriever.py contains unexpected imports: {non_standard_imports}"
        )


class TestAgentDependencyDirection:
    """Verify agent.py imports only permitted layers."""

    def test_agent_has_no_forbidden_imports(self):
        """agent.py must not import from Prompt Builder, Hope Engine, API, or evaluation."""
        filepath = _get_file_path("engine/memory/agent.py")
        imports = _get_imports(filepath)
        
        forbidden_found = [imp for imp in imports if any(f in imp for f in FORBIDDEN_MODULES)]
        
        assert not forbidden_found, (
            f"agent.py contains forbidden imports: {forbidden_found}. "
            f"Forbidden modules: {FORBIDDEN_MODULES}"
        )

    def test_agent_only_imports_permitted_layers(self):
        """agent.py should only import from permitted layers."""
        filepath = _get_file_path("engine/memory/agent.py")
        imports = _get_imports(filepath)
        
        permitted_prefixes = [
            "engine.memory",
            "services.memory_service",
            "engine.provider",
            "engine.state",
            "typing",
            "__future__",
            "datetime",
        ]
        
        non_permitted_imports = [
            imp for imp in imports 
            if not any(imp.startswith(p) for p in permitted_prefixes)
        ]
        
        assert not non_permitted_imports, (
            f"agent.py contains unexpected imports: {non_permitted_imports}"
        )


class TestMemoryModuleDependencyDirection:
    """Verify overall memory module dependency direction."""

    def test_no_memory_module_imports_api(self):
        """No memory module should import from API layer."""
        memory_dir = _get_file_path("engine/memory")
        
        for filename in os.listdir(memory_dir):
            if filename.endswith(".py") and not filename.startswith("_"):
                filepath = os.path.join(memory_dir, filename)
                imports = _get_imports(filepath)
                
                api_imports = [imp for imp in imports if imp.startswith("api")]
                assert not api_imports, (
                    f"{filename} contains forbidden API imports: {api_imports}"
                )

    def test_no_memory_module_imports_evaluation(self):
        """No memory module should import from evaluation layer."""
        memory_dir = _get_file_path("engine/memory")
        
        for filename in os.listdir(memory_dir):
            if filename.endswith(".py") and not filename.startswith("_"):
                filepath = os.path.join(memory_dir, filename)
                imports = _get_imports(filepath)
                
                eval_imports = [imp for imp in imports if imp.startswith("evaluation")]
                assert not eval_imports, (
                    f"{filename} contains forbidden evaluation imports: {eval_imports}"
                )

    def test_no_memory_module_imports_frontend(self):
        """No memory module should import from frontend."""
        memory_dir = _get_file_path("engine/memory")
        
        for filename in os.listdir(memory_dir):
            if filename.endswith(".py") and not filename.startswith("_"):
                filepath = os.path.join(memory_dir, filename)
                imports = _get_imports(filepath)
                
                frontend_imports = [imp for imp in imports if imp.startswith("frontend")]
                assert not frontend_imports, (
                    f"{filename} contains forbidden frontend imports: {frontend_imports}"
                )

    def test_no_memory_module_imports_hope_engine(self):
        """No memory module should import from Hope Engine directly."""
        memory_dir = _get_file_path("engine/memory")
        
        for filename in os.listdir(memory_dir):
            if filename.endswith(".py") and not filename.startswith("_"):
                filepath = os.path.join(memory_dir, filename)
                imports = _get_imports(filepath)
                
                hope_imports = [imp for imp in imports if imp.startswith("engine.hope")]
                assert not hope_imports, (
                    f"{filename} contains forbidden Hope Engine imports: {hope_imports}"
                )

    def test_no_memory_module_imports_prompt_builder(self):
        """No memory module should import from Prompt Builder."""
        memory_dir = _get_file_path("engine/memory")
        
        for filename in os.listdir(memory_dir):
            if filename.endswith(".py") and not filename.startswith("_"):
                filepath = os.path.join(memory_dir, filename)
                imports = _get_imports(filepath)
                
                prompt_imports = [imp for imp in imports if imp.startswith("engine.prompt")]
                assert not prompt_imports, (
                    f"{filename} contains forbidden Prompt Builder imports: {prompt_imports}"
                )
