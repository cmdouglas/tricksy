from __future__ import annotations

from collections.abc import MutableSequence
from random import Random
from typing import Any

import pytest

from tricksy.games.spades.cards import DECK_NAMES, DeckName
from tricksy.games.spades.events import HandDealt, move_for_event
from tricksy.games.spades.game import apply_move, new_game
from tricksy.games.spades.house_rules import HouseRules

from ._helpers import PLAYERS, random_game


class _RecordedDeals(Random):
    """Deals what the log says, as ``tricksy.storage.replay`` does for 42."""

    def __init__(self, deals: list[HandDealt]) -> None:
        super().__init__()
        self._deals = iter(deals)

    def shuffle(self, x: MutableSequence[Any]) -> None:
        x[:] = [card for _, held in next(self._deals).hands for card in held]


@pytest.mark.parametrize("deck", DECK_NAMES)
def test_a_log_played_again_gives_the_same_game(deck: DeckName) -> None:
    config = HouseRules(points_to_win=200, losing_score=-200, deck=deck)
    states, log = random_game(config, seed=6)
    deals = [event for event in log if isinstance(event, HandDealt)]
    assert len(deals) >= 2

    rng = _RecordedDeals(deals)
    replayed = [new_game("g", PLAYERS, config, rng=rng)]
    for event in log:
        move = move_for_event(event)
        assert (move is None) == isinstance(event, HandDealt)
        if move is not None:
            replayed.append(apply_move(replayed[-1], move, rng=rng))
    assert replayed == states
