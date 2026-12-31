"""Enforces the rule ``tricksy/bots/__init__.py`` states: a bot is a client that knows the rules,
so it may import ``tricksy.games`` but nothing from ``tricksy.storage``, ``tricksy.api`` or
``tricksy.cli``. With no path to ``STATE``, "a bot cannot see a hand it should not" is checked
rather than claimed (DESIGN.md §13).

``project`` and ``new_game``/``apply_move`` are barred too: they consume or produce a real
``GameState``, and the only state a bot should ever start from is the view it was sent.

Static analysis for the reason ``tests/cli/test_layering.py`` gives.
"""

from __future__ import annotations

import ast
from pathlib import Path

import tricksy.bots

_FORBIDDEN_PREFIXES = (
    "boto3",
    "tricksy.api",
    "tricksy.cli",
    "tricksy.games.registry",
    "tricksy.games.spades.game",
    "tricksy.games.spades.projection",
    "tricksy.games.texas42.game",
    "tricksy.games.texas42.projection",
    "tricksy.notifications",
    "tricksy.storage",
)


def _imported_modules(source_path: Path) -> set[str]:
    tree = ast.parse(source_path.read_text(), filename=str(source_path))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            modules.add(node.module)
            modules.update(f"{node.module}.{alias.name}" for alias in node.names)
    return modules


def _is_forbidden(module: str) -> bool:
    return any(
        module == prefix or module.startswith(f"{prefix}.") for prefix in _FORBIDDEN_PREFIXES
    )


def test_no_module_under_bots_can_reach_a_real_game_state() -> None:
    root = Path(tricksy.bots.__file__).parent
    violations = {
        str(path.relative_to(root)): forbidden
        for path in sorted(root.rglob("*.py"))
        if (forbidden := {m for m in _imported_modules(path) if _is_forbidden(m)})
    }
    assert not violations, f"tricksy.bots modules importing forbidden layers: {violations}"
