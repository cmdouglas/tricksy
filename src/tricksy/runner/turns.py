"""Playing a bot's turn over the public API."""

from __future__ import annotations

from random import Random
from typing import Any, Final

from tricksy.bots.policy import choose
from tricksy.cli.api import ApiClient, ApiError
from tricksy.games.texas42.house_rules import HouseRules

#: What the server says when the position a move was chosen from is no longer the current one.
_OVERTAKEN: Final = frozenset({"OUT_OF_TURN", "VERSION_CONFLICT", "ILLEGAL_MOVE"})


def play_turns(client: ApiClient, game_id: str, player_id: str) -> int:
    """Move in ``game_id`` until it is not ``player_id``'s turn, and return how many moves that was.

    It has to loop because winning a trick means leading the next one: the turn never leaves this
    seat, so nothing would wake the bot a second time.

    Safe to run twice at once. Each move is keyed to the version of the game it was chosen from, so
    the server applies at most one per position, and a run that has been overtaken looks again
    rather than insisting.
    """
    moves = 0
    game = client.request("GET", f"/games/{game_id}")
    while game["view"] is not None and game["view"]["legal_moves"]:
        version = game["version"]
        key = f"bot:{player_id}:{version}"
        # Seeded by the position, so that two runs looking at it also choose the same move.
        move = choose(game["view"], _house_rules(game["house_rules"]), Random(f"{game_id}:{key}"))
        try:
            game = client.request("POST", f"/games/{game_id}/moves", json=move, idempotency_key=key)
            moves += 1
        except ApiError as exc:
            if exc.code not in _OVERTAKEN:
                raise
            game = client.request("GET", f"/games/{game_id}")
            if game["version"] == version:
                # Nobody overtook us. The server really does object to this move.
                raise
    return moves


def _house_rules(rules: dict[str, Any]) -> HouseRules:
    return HouseRules(**{**rules, "enabled_contracts": frozenset(rules["enabled_contracts"])})
