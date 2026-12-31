"""Enforces invariant 1 over every engine: it is pure, so it can reach nothing else in ``tricksy``.
Nor may one engine import another, since games share no rules (DESIGN.md §15.2)."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

import tricksy.games

_ROOT = Path(tricksy.games.__file__).parent
_ENGINES = sorted(path.name for path in _ROOT.iterdir() if (path / "__init__.py").exists())


def _imported_modules(source_path: Path) -> set[str]:
    modules: set[str] = set()
    for node in ast.walk(ast.parse(source_path.read_text(), filename=str(source_path))):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level <= 1 or source_path.parent.parent != _ROOT, "leaves its engine"
            if node.level == 0 and node.module is not None:
                modules.add(node.module)
    return modules


def test_every_engine_is_checked() -> None:
    assert _ENGINES == ["spades", "texas42"]


@pytest.mark.parametrize("engine", _ENGINES)
def test_an_engine_imports_only_itself_and_what_all_games_share(engine: str) -> None:
    shared = ("engine", "errors", "ids")
    allowed = tuple(f"tricksy.games.{name}" for name in (engine, *shared))
    violations = {
        str(path.relative_to(_ROOT)): wrong
        for path in sorted((_ROOT / engine).rglob("*.py"))
        if (
            wrong := {
                module
                for module in _imported_modules(path)
                if module.split(".")[0] in ("boto3", "botocore", "tricksy")
                and not any(module == name or module.startswith(f"{name}.") for name in allowed)
            }
        )
    }
    assert not violations
