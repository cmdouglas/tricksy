"""Choosing a move, for spades (DESIGN.md §15.4).

:func:`choose` is the whole bot as far as a game is concerned: a view in, one of that view's own
``legal_moves`` out. It does no I/O, and its randomness is injected, so the same view and seed
always give the same move.
"""

from __future__ import annotations

from collections.abc import Mapping
from random import Random
from typing import Any, Final

from tricksy.games.spades.house_rules import HouseRules

from ..sampler import DealSampler, pieces_in
from . import bidding
from .cards import Deck
from .heuristics import play_to_the_bids
from .knowledge import read_view
from .prospects import Prospects
from .simulator import play_out

#: Imagined deals for each card played. In tournaments 40 clearly beat 10, and 120 did a little
#: better again.
DEFAULT_SAMPLES: Final = 100

#: How many times more to imagine for a bid. There is one to a hand, and it matters more than any
#: card.
_BIDDING_FACTOR: Final = 2


def choose(
    view: Mapping[str, Any],
    house_rules: HouseRules,
    rng: Random,
    *,
    samples: int = DEFAULT_SAMPLES,
) -> dict[str, Any]:
    """The move to make, taken from ``view["legal_moves"]``."""
    legal = view["legal_moves"]
    if not legal:
        raise ValueError("it is not this seat's turn")
    if len(legal) == 1:
        only: dict[str, Any] = legal[0]
        return only
    if view["phase"] == "BIDDING":
        return bidding.choose_bid(view, house_rules, rng, samples=samples * _BIDDING_FACTOR)
    return _choose_card(view, house_rules, rng, samples)


def _choose_card(
    view: Mapping[str, Any], house_rules: HouseRules, rng: Random, samples: int
) -> dict[str, Any]:
    """Try every card worth telling apart against the same sampled deals, and keep the one that
    leaves the best chance of winning the game."""
    table, knowledge, played_by = read_view(view, house_rules)
    deck, seat = table.deck, knowledge.seat
    legal = deck.mask_of(move["card"] for move in view["legal_moves"])
    between = knowledge.unseen | (1 << table.best if table.led else 0)
    cards = _distinct(deck, legal, between)
    card = cards[0]
    if len(cards) > 1:
        prospects = Prospects(view, house_rules)
        worth = [0.0] * len(cards)
        for deal in bidding.likely_deals(
            DealSampler(knowledge),
            deck,
            bidding.informed_bids(view),
            played_by,
            seat,
            rng,
            samples,
        ):
            for index, card in enumerate(cards):
                after = table.copy()
                after.play(card)
                hands = list(deal)
                hands[seat] &= ~(1 << card)
                taken = play_out(after, hands, play_to_the_bids).taken
                worth[index] += prospects.after(table.bids, taken)
        card = cards[max(range(len(cards)), key=worth.__getitem__)]
    return next(move for move in view["legal_moves"] if deck.number_of(move["card"]) == card)


def _distinct(deck: Deck, legal: int, between: int) -> list[int]:
    """One card for each run in ``legal`` that nobody holds a card in the middle of, since such
    cards all do the same. The lowest, as people play them."""
    distinct: list[int] = []
    previous = -1
    for card in pieces_in(legal):
        gap = (1 << card) - (1 << previous + 1) if previous >= 0 else 0
        if previous < 0 or not deck.suit_of[card] >> previous & 1 or gap & between:
            distinct.append(card)
        previous = card
    return distinct
