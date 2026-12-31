"""Real hands with any deck, for holding the simulator and the sampler to the engine."""

from __future__ import annotations

from collections.abc import Iterator
from random import Random

from tricksy.bots.spades.cards import deck_named
from tricksy.games.spades.cards import DeckName
from tricksy.games.spades.game import apply_move, legal_moves, new_game
from tricksy.games.spades.house_rules import HouseRules
from tricksy.games.spades.state import GameState, Phase, Seat

from ...games.spades._helpers import PLAYERS, bid_all


def random_hand(
    deck: DeckName, rng: Random, *, lowest_club_leads: bool = False
) -> Iterator[GameState]:
    """Every state of one hand at which somebody has a card to play."""
    config = HouseRules(deck=deck, lowest_club_leads=lowest_club_leads)
    state = new_game("g-bots", PLAYERS, config, rng=rng)
    state = bid_all(state, *(rng.randrange(5) for _ in Seat))
    while state.last_hand is None:
        assert state.phase is Phase.PLAYING and state.to_act is not None
        yield state
        state = apply_move(state, rng.choice(legal_moves(state, PLAYERS[state.to_act])), rng=rng)


def hands_of(state: GameState) -> list[int]:
    assert state.hand is not None
    deck = deck_named(state.config.deck)
    return [deck.mask_of(map(str, state.hand.hands[seat])) for seat in Seat]
