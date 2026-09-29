"""Architecture guard: enforce the dependency-direction rules from docs/architecture.md.

- ``domain/`` must never import ``streamlit``, ``plotly``, or ``yfinance``
  (section 3: "domain은 ui와 data를 import하지 않는다").
- ``ui/tabs/*.py`` modules must not import each other (section 3: "탭 모듈끼리는
  서로 import하지 않는다").

Uses AST parsing rather than a runtime import so the check does not require
optional dependencies (e.g. streamlit) to be installed to run.
"""

from __future__ import annotations

import ast
from pathlib import Path

_SRC_ROOT = Path(__file__).resolve().parents[1] / "src" / "markov_regime"
_BANNED_DOMAIN_IMPORTS = {"streamlit", "plotly", "yfinance"}


def _iter_python_files(directory: Path) -> list[Path]:
    if not directory.exists():
        return []
    return sorted(directory.rglob("*.py"))


def _top_level_module(dotted_name: str) -> str:
    return dotted_name.split(".", 1)[0]


def _imported_top_level_modules(tree: ast.Module) -> set[str]:
    """Collect top-level module names from ``import x`` and ``from x import y``.

    Relative imports (``from . import y`` / ``from .x import y``) are excluded
    here; callers that care about intra-package imports handle those via
    ``node.level``.
    """
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                modules.add(_top_level_module(alias.name))
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            modules.add(_top_level_module(node.module))
    return modules


def test_domain_imports_no_streamlit_plotly_yfinance() -> None:
    domain_dir = _SRC_ROOT / "domain"
    violations: dict[str, set[str]] = {}

    for path in _iter_python_files(domain_dir):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        banned_found = _imported_top_level_modules(tree) & _BANNED_DOMAIN_IMPORTS
        if banned_found:
            violations[str(path.relative_to(_SRC_ROOT))] = banned_found

    assert not violations, f"domain/ must not import streamlit/plotly/yfinance, found: {violations}"


def _sibling_tab_names_imported(tree: ast.Module, own_stem: str, tab_names: set[str]) -> set[str]:
    found: set[str] = set()
    for module in _imported_top_level_modules(tree):
        if module in tab_names and module != own_stem:
            found.add(module)
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level >= 1:
            # from . import other_tab  -> module is None, names carry other_tab
            # from .other_tab import x -> module is "other_tab"
            if node.module is None:
                candidates = [alias.name for alias in node.names]
            else:
                candidates = [node.module]
            for candidate in candidates:
                top = _top_level_module(candidate)
                if top in tab_names and top != own_stem:
                    found.add(top)
    return found


def test_tabs_do_not_import_each_other() -> None:
    tabs_dir = _SRC_ROOT / "ui" / "tabs"
    tab_files = [p for p in _iter_python_files(tabs_dir) if p.stem != "__init__"]
    tab_names = {p.stem for p in tab_files}

    violations: dict[str, set[str]] = {}
    for path in tab_files:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        found = _sibling_tab_names_imported(tree, path.stem, tab_names)
        if found:
            violations[path.name] = found

    assert not violations, f"ui/tabs modules must not import each other, found: {violations}"
