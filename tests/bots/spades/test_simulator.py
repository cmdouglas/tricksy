"""The simulator is a second implementation of the rules, and this is what makes that acceptable:
real hands with every deck go through both it and the engine, and they must agree on every legal
card and every trick."""

from __future__ import annotations

from random import Random

import pytest

from tricksy.bots.spades.cards import ALL_CARDS, deck_named
from tricksy.bots.spades.knowledge import read_view
from tricksy.bots.spades.simulator import Table, play_out
from tricksy.games.spades.cards import DECK_NAMES, DeckName
from tricksy.games.spades.projection import project

from ...games.spades._helpers import PLAYERS
from ._helpers import hands_of, random_hand


@pytest.mark.parametrize("club", [False, True], ids=["any-lead", "club-leads"])
@pytest.mark.parametrize("deck", DECK_NAMES)
def test_random_hands_play_identically(deck: DeckName, club: bool) -> None:
    rng = Random(f"{deck}-equivalence")
    for _ in range(20):
        for state in random_hand(deck, rng, lowest_club_leads=club):
            assert state.hand is not None and state.to_act is not None
            view = project(state, PLAYERS[state.to_act])
            table, knowledge, _ = read_view(view, state.config)
            assert table.to_act == state.to_act
            assert table.broken == view["spades_broken"]
            winners = [trick.winner for trick in state.hand.completed_tricks]
            assert table.taken == [winners.count(seat) for seat in PLAYERS]
            legal = table.legal_plays(knowledge.hand)
            assert legal == table.deck.mask_of(move["card"] for move in view["legal_moves"])


@pytest.mark.parametrize("deck", DECK_NAMES)
def test_every_card_is_played_and_every_trick_taken(deck: DeckName) -> None:
    rng = Random(3)
    state = next(random_hand(deck, rng))
    table, hands = Table(deck_named(deck), 1, (3, 3, 3, 3)), hands_of(state)
    before = list(hands)
    final = play_out(table, hands, lambda now, hand: _lowest(now.legal_plays(hand)))
    assert final.played == ALL_CARDS and sum(final.taken) == 13
    # Playing out leaves the starting position alone.
    assert hands == before and table.played == 0 and table.taken == [0, 0, 0, 0]


def _lowest(cards: int) -> int:
    return (cards & -cards).bit_length() - 1
