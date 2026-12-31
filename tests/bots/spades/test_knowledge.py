"""What a seat knows against the engine: the deals it allows must be exactly those that could have
produced what the seat has seen, no more and no fewer. Drawing them evenly is the shared sampler's
business, and is tested with 42."""

from __future__ import annotations

from collections.abc import Iterator
from itertools import combinations
from random import Random

import pytest

from tricksy.bots.sampler import SEATS, DealSampler, Knowledge, mask_of, pieces_in
from tricksy.bots.spades.cards import deck_named
from tricksy.bots.spades.knowledge import read_view
from tricksy.games.spades.cards import DECK_NAMES, DeckName, parse
from tricksy.games.spades.house_rules import HouseRules
from tricksy.games.spades.projection import project
from tricksy.games.spades.state import GameState, HandState, Seat, Trick
from tricksy.games.spades.tricks import legal_plays, spades_broken

from ...games.spades._helpers import PLAYERS
from ._helpers import hands_of, random_hand


def _could_have_happened(state: GameState, hands: list[int]) -> bool:
    """Whether every card so far would have been legal had the unplayed ones been ``hands``. Asks
    the engine directly, sharing nothing with how the bot reasons about it."""
    hand, deck = state.hand, state.config.deck
    assert hand is not None
    names = deck_named(deck).names
    held = {seat: {parse(names[card]) for card in pieces_in(hands[seat])} for seat in Seat}
    tricks = (*hand.completed_tricks, hand.current_trick)
    for trick in tricks:
        for play in trick.plays:
            held[play.seat].add(play.card)
    if any(len(cards) != 13 for cards in held.values()):
        return False
    done: tuple[Trick, ...] = ()
    for trick in tricks:
        for position, play in enumerate(trick.plays):
            so_far = Trick(trick.plays[:position])
            broken = spades_broken(HandState(hand.dealer, {}, (), done, so_far), deck)
            if play.card not in legal_plays(tuple(held[play.seat]), so_far, deck, broken=broken):
                return False
            held[play.seat].remove(play.card)
        done = (*done, trick)
    return True


def _known_to_the_player(state: GameState) -> Knowledge:
    assert state.to_act is not None
    return read_view(project(state, PLAYERS[state.to_act]), state.config)[1]


@pytest.mark.parametrize("deck", DECK_NAMES)
def test_every_sampled_deal_could_really_have_happened(deck: DeckName) -> None:
    rng = Random(f"{deck}-sound")
    for _ in range(4):
        for state in random_hand(deck, rng):
            sampler = DealSampler(_known_to_the_player(state))
            for _ in range(3):
                deal = sampler.sample(rng)
                assert state.to_act is not None
                assert deal[state.to_act] == hands_of(state)[state.to_act]
                assert _could_have_happened(state, deal)


def _all_deals(knowledge: Knowledge) -> Iterator[list[int]]:
    """Every way to share out the unseen cards by hand size alone."""
    first, second, third = (seat for seat in range(SEATS) if seat != knowledge.seat)
    unseen = set(pieces_in(knowledge.unseen))
    for a in combinations(sorted(unseen), knowledge.sizes[first]):
        for b in combinations(sorted(unseen - set(a)), knowledge.sizes[second]):
            deal = [0] * SEATS
            deal[knowledge.seat] = knowledge.hand
            deal[first], deal[second] = mask_of(a), mask_of(b)
            deal[third] = knowledge.unseen & ~deal[first] & ~deal[second]
            yield deal


@pytest.mark.parametrize("deck", DECK_NAMES)
def test_no_possible_deal_is_left_out(deck: DeckName) -> None:
    rng = Random(f"{deck}-complete")
    for _ in range(8):
        for state in random_hand(deck, rng):
            assert state.hand is not None
            if len(state.hand.completed_tricks) < 11:
                continue
            knowledge = _known_to_the_player(state)
            possible = [d for d in _all_deals(knowledge) if _could_have_happened(state, d)]
            assert hands_of(state) in possible
            assert DealSampler(knowledge).count == len(possible)


def test_leading_a_spade_too_soon_shows_there_was_nothing_else() -> None:
    """It takes a hand of nothing but spades, which random play hardly ever meets."""
    view = {
        "hand": ["2C", "3C"],
        "seat": 0,
        "dealer": 0,
        "bids": [],
        "completed_tricks": [],
        "current_trick": {"plays": [{"seat": 1, "card": "AS"}], "winner": None},
    }
    _, knowledge, _ = read_view(view, HouseRules())
    deck = deck_named("standard")
    assert knowledge.ruled_out[1] == sum(deck.suits[:3])


def test_there_is_nothing_to_know_between_hands() -> None:
    with pytest.raises(ValueError, match="no hand in progress"):
        read_view({"hand": None, "hand_is_hidden": False}, HouseRules())
