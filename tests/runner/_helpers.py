"""Playing one person's seat at a table of bots. Not collected as a test module."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ..api._helpers import Client, submit


def table_of_bots(person: Client, seat: int = 0, kind: str = "texas42", **house_rules: Any) -> str:
    """A dealt game with ``person`` in ``seat`` and bots in the other three."""
    game_id = person.create_game(seat=seat, kind=kind, **house_rules)
    for other in range(4):
        if other != seat:
            response = person.post(f"/games/{game_id}/bots", {"seat": other})
            assert response.status_code == 201, response.text
    return game_id


def play_with_bots(
    person: Client, game_id: str, let_bots_play: Callable[[], None], move: int = 0
) -> int:
    """Play to the end, the person always making the first legal move, or whichever ``move`` says.
    Returns the final version. Fails if the bots ever leave the game waiting on one of them."""
    for _ in range(300):
        let_bots_play()
        game = person.view(game_id)
        if game["status"] == "COMPLETE":
            return int(game["version"])
        moves = game["view"]["legal_moves"]
        assert moves, f"the game is waiting for seat {game['view']['to_act']}, a bot"
        response = submit(person, game_id, moves[move])
        assert response.status_code == 200, response.text
    raise AssertionError("the game never finished")
