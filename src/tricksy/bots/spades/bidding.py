"""Bidding, and what somebody else's bid says about their hand (DESIGN.md §15.4).

Every bid worth considering is tried against the same sampled deals. For each deal the seats still
to bid are imagined doing so, the hand is played out, and the bid that leaves the best chance of
winning the game is made. Imagining their bids needs a guess at them: :func:`estimate` is that
guess, too rough to bid our own hand on, but quick, and right on average. It also works the other
way round: a sampled deal in which somebody's hand looks nothing like what they bid is unlikely to
be the one.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from functools import lru_cache
from math import exp
from random import Random
from typing import Any, Final

from tricksy.games.spades.house_rules import HouseRules

from ..sampler import SEATS, DealSampler
from .cards import Deck
from .heuristics import play_to_the_bids
from .knowledge import read_view
from .prospects import Prospects
from .simulator import play_out

#: Bids this far either side of the estimate are tried, and nil.
_BELOW, _ABOVE = 2, 3

#: How far a bid is usually from the estimate of the hand behind it. The larger it is, the less a
#: bid is taken to say.
_LOOSENESS: Final = 1.2

#: The estimate below which others are imagined bidding nil, if their spades are low and few.
_NIL_BELOW: Final = 1.6


#: How often our side must expect to make a bid before it is considered. Far behind, a hopeless one
#: looks good on paper, because both partners are then imagined fighting for every trick. A partner
#: takes a bid at its word.
_HONEST: Final = 0.5


@lru_cache(maxsize=1 << 15)
def estimate(deck: Deck, hand: int) -> float:
    """Roughly the tricks a dealt hand takes.

    Fitted by least squares to thousands of played-out hands, then rounded. It is typically one
    trick out either way, with any of the decks.
    """
    held = hand & deck.spades
    spades = held.bit_count()
    top = deck.spades.bit_length() - 1
    tricks = -0.8 + 0.5 * spades
    tricks += 0.95 * (held >> top & 1) + 0.7 * (held >> top - 1 & 1) + 0.5 * (held >> top - 2 & 1)
    for suit in deck.suits[:3]:
        cards = hand & suit
        length = cards.bit_count()
        ace = suit.bit_length() - 1
        tricks += cards >> ace & 1
        if length >= 2:
            tricks += 0.6 * (cards >> ace - 1 & 1)
        else:
            # Short enough to trump, with a spade to do it.
            tricks += (0.4 - 0.15 * length) * min(spades, 3)
        if length >= 3:
            tricks += 0.2 * (cards >> ace - 2 & 1)
    return tricks


def _looks_nil(deck: Deck, hand: int) -> bool:
    held = hand & deck.spades
    return (
        held.bit_count() <= 3
        and held < 1 << deck.spades.bit_length() - 4
        and estimate(deck, hand) < _NIL_BELOW
    )


def likely_bid(deck: Deck, hand: int, config: HouseRules) -> int:
    """What somebody dealt ``hand`` would probably bid."""
    if config.nil and _looks_nil(deck, hand):
        return 0
    return max(1, round(estimate(deck, hand)))


def _plausibility(deck: Deck, hand: int, bid: int) -> float:
    """How well a dealt hand explains the bid made on it, as a share of the best it could."""
    if bid == 0:
        return 1.0 if _looks_nil(deck, hand) else 0.1
    off = (estimate(deck, hand) - bid) / _LOOSENESS
    # Never nothing: people bid oddly.
    return 0.02 + exp(-off * off / 2)


def likely_deals(
    sampler: DealSampler,
    deck: Deck,
    bids: Sequence[int],
    played_by: Sequence[int],
    seat: int,
    rng: Random,
    count: int,
    *,
    choices: int = 4,
) -> list[list[int]]:
    """``count`` deals of what is still held, drawn from ``choices`` times as many in proportion to
    how well they explain the bids that have been made."""
    others = [other for other in range(SEATS) if other != seat and bids[other] >= 0]
    if not others or choices == 1:
        return [sampler.sample(rng) for _ in range(count)]
    deals = [sampler.sample(rng) for _ in range(count * choices)]
    weights = []
    for deal in deals:
        weight = 1.0
        for other in others:
            weight *= _plausibility(deck, deal[other] | played_by[other], bids[other])
        weights.append(weight)
    return rng.choices(deals, weights, k=count)


def choose_bid(
    view: Mapping[str, Any], config: HouseRules, rng: Random, *, samples: int
) -> dict[str, Any]:
    """The bid that leaves our side the best chance of winning the game."""
    table, knowledge, played_by = read_view(view, config)
    deck, seat = table.deck, knowledge.seat
    guess = round(estimate(deck, knowledge.hand))
    options: list[dict[str, Any]] = [
        move
        for move in view["legal_moves"]
        if move["tricks"] == 0 or guess - _BELOW <= move["tricks"] <= max(guess, 0) + _ABOVE
    ]
    prospects = Prospects(view, config)
    deals = likely_deals(DealSampler(knowledge), deck, table.bids, played_by, seat, rng, samples)
    worth, made = [0.0] * len(options), [0] * len(options)
    ours = seat, (seat + 2) % SEATS
    for deal in deals:
        if table.opening:
            table.to_act = next(s for s, hand in enumerate(deal) if hand & table.opening)
        bids = [
            bid if bid >= 0 else likely_bid(deck, hand, config)
            for bid, hand in zip(table.bids, deal, strict=True)
        ]
        for index, move in enumerate(options):
            bids[seat] = move["tricks"]
            table.bids = tuple(bids)
            taken = play_out(table, deal, play_to_the_bids).taken
            worth[index] += prospects.after(bids, taken)
            made[index] += sum(taken[s] for s in ours if bids[s]) >= sum(bids[s] for s in ours)
    # Nil says what it is, whatever the odds, and the least there is to bid promises nothing.
    least = next(index for index, move in enumerate(options) if move["tricks"])
    honest = [
        index
        for index, move in enumerate(options)
        if not move["tricks"] or index == least or made[index] >= _HONEST * samples
    ]
    return options[max(honest, key=worth.__getitem__)]
