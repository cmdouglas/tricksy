"""Real games as one player sees them, for the web client's own tests (ROADMAP.md 8.5).

The site plays moves back by comparing two views, so its tests want every view of a game in order.
Run this to rewrite the file after changing what ``project()`` returns::

    uv run python -m tests.web.recorded_games
"""

from __future__ import annotations

import json
from pathlib import Path
from random import Random
from typing import Any

from tricksy.games.texas42.game import new_game
from tricksy.games.texas42.house_rules import HouseRules
from tricksy.games.texas42.projection import project
from tricksy.games.texas42.state import GameState, Seat

from ..games.texas42._helpers import PLAYERS, drive_to_game_over, player_of, prefer_contract

PATH = Path(__file__).parents[2] / "web/src/game/recorded-games.json"


def record() -> str:
    games = {name: _record(name) for name in ("standard", "nello", "sevens", "plunge")}
    return json.dumps(games, separators=(",", ":")) + "\n"


def _record(contract: str) -> list[dict[str, Any]]:
    # Anybody may plunge, or no hand dealt here would. Two hands or more, to cross a deal.
    rules = HouseRules(
        contract_options={"plunge": {"minimum_doubles": 0}},
        marks_to_win=5 if contract == "plunge" else 2,
    )
    rng = Random(1)
    state = new_game("RECORD", PLAYERS, rules, rng=rng)
    states: list[GameState] = [state]
    drive_to_game_over(state, prefer_contract(contract), rng, on_state=states.append)
    # The moves on offer are most of a view's size, and playing back does not look at them.
    return [project(each, player_of(Seat.EAST)) | {"legal_moves": []} for each in states]


if __name__ == "__main__":
    PATH.write_text(record())
