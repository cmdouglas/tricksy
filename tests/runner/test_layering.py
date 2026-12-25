"""The runner plays through the API, so the only storage it may import is what signs a bot in
(DESIGN.md §13.4). It never reaches a stored game, nor the engine's own state."""

from __future__ import annotations

import ast
from pathlib import Path

import tricksy.runner

_ALLOWED = {
    "tricksy.bots.policy",
    "tricksy.cli.api",
    "tricksy.games.texas42.house_rules",
    "tricksy.notifications.handler",
    "tricksy.storage.accounts",
    "tricksy.storage.bots",
    "tricksy.storage.schema",
}


def test_the_runner_imports_only_what_it_needs() -> None:
    imported = {
        node.module
        for path in Path(tricksy.runner.__file__).parent.glob("*.py")
        for node in ast.walk(ast.parse(path.read_text()))
        if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module is not None
    }
    assert {module for module in imported if module.startswith("tricksy")} == _ALLOWED
