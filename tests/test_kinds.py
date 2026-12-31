"""Every game is in every layer's table, and nothing else knows which games there are (DESIGN.md
§15.2)."""

from __future__ import annotations

import ast
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest

import tricksy
from tricksy.api.kinds import KINDS
from tricksy.bots import BOTS
from tricksy.cli.kinds import KINDS as CLI_KINDS
from tricksy.games.registry import DEFAULT_KIND, ENGINES
from tricksy.storage.codecs import CODECS

_ROOT = Path(tricksy.__file__).parent
_GAMES = {path.parent.name for path in (_ROOT / "games").glob("*/__init__.py")}

#: Where a layer keeps what it has for one game, as ``<kind>.py`` or a package, and the table of
#: them beside it.
_PER_GAME = ("api/kinds", "bots", "games", "storage/codecs")


@pytest.mark.parametrize("table", [CODECS, KINDS, CLI_KINDS], ids=["codecs", "api", "cli"])
def test_a_game_the_server_can_play_is_in_every_table(table: Mapping[str, Any]) -> None:
    assert table.keys() == ENGINES.keys()


def test_the_website_shows_every_game_the_server_can_play() -> None:
    games = _ROOT.parents[1] / "web/src/games"
    assert {path.parent.name for path in games.glob("*/index.ts")} == ENGINES.keys()


def test_only_the_games_named_here_have_no_bots() -> None:
    """Their tables refuse them. Nothing else would say that a game had been forgotten."""
    assert ENGINES.keys() - BOTS.keys() == {"spades"}  # until ROADMAP.md 9.7
    assert BOTS.keys() <= ENGINES.keys()


def test_each_engine_is_listed_under_its_own_name() -> None:
    assert {kind: engine.GAME_KIND for kind, engine in ENGINES.items()} == {
        kind: kind for kind in ENGINES
    }
    assert DEFAULT_KIND in ENGINES


def test_no_two_games_share_the_id_of_a_prebuilt_rule_set() -> None:
    ids = [rules.rule_set_id for engine in ENGINES.values() for rules in engine.PREBUILT_RULES]
    assert len(ids) == len(set(ids))


def test_only_the_code_for_a_game_imports_its_engine() -> None:
    engines = [["tricksy", "games", game] for game in _GAMES]
    violations = {}
    for path in sorted(_ROOT.rglob("*.py")):
        relative = path.relative_to(_ROOT)
        if any(relative.is_relative_to(place) for place in _PER_GAME):
            continue
        named = {
            f"{node.module}.{alias.name}"
            for node in ast.walk(ast.parse(path.read_text()))
            if isinstance(node, ast.ImportFrom)
            for alias in node.names
        }
        if wrong := {name for name in named if name.split(".")[:3] in engines}:
            violations[str(relative)] = wrong
    assert not violations
