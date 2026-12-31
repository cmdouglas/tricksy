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

from tricksy.games.spades import projection as spades
from tricksy.games.spades.house_rules import HouseRules as SpadesRules
from tricksy.games.texas42.events import Event, events_for_move, hand_dealt_event
from tricksy.games.texas42.game import new_game
from tricksy.games.texas42.house_rules import HouseRules
from tricksy.games.texas42.moves import Move
from tricksy.games.texas42.projection import project, review
from tricksy.games.texas42.state import GameState, Seat

from ..games.spades import _helpers as spades_helpers
from ..games.texas42._helpers import PLAYERS, drive_to_game_over, player_of, prefer_contract

PATH = Path(__file__).parents[2] / "web/src/games/texas42/recorded-games.json"
REVIEW_PATH = PATH.with_name("recorded-review.json")
#: Chosen for a game of two hands, in which a nil is bid.
SPADES_SEED = 0
SPADES_PATH = PATH.parents[1] / "spades/recorded-game.json"


def record() -> str:
    games = {name: _record(name) for name in ("standard", "nello", "sevens", "plunge")}
    return json.dumps(games, separators=(",", ":")) + "\n"


def record_review() -> str:
    """A finished game to look back through, as ``review()`` returns it."""
    rng = Random(1)
    state = new_game("RECORD", PLAYERS, HouseRules(marks_to_win=2), rng=rng)
    assert state.hand is not None
    events: list[Event] = [hand_dealt_event(state.hand)]

    def log(before: GameState, move: Move, after: GameState) -> None:
        events.extend(events_for_move(before, move, after))

    final = drive_to_game_over(state, prefer_contract("standard"), rng, on_transition=log)
    return json.dumps(review(final, events), separators=(",", ":")) + "\n"


def record_spades() -> str:
    """One short game with every view of it, and what may be seen of it afterwards. Its deck is the
    one where a diamond is a spade."""
    rules = SpadesRules(points_to_win=100, losing_score=-100, deck="jokers_and_deuces")
    states, log = spades_helpers.random_game(rules, seed=SPADES_SEED)
    east = next(name for seat, name in spades_helpers.PLAYERS.items() if seat.name == "EAST")
    views = [spades.project(state, east) | {"legal_moves": []} for state in states]
    game = {"views": views, "review": spades.review(states[-1], log)}
    return json.dumps(game, separators=(",", ":")) + "\n"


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
    REVIEW_PATH.write_text(record_review())
    SPADES_PATH.write_text(record_spades())
