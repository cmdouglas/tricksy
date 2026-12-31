"""Choosing a move (DESIGN.md §13.2).

:func:`choose` is the whole bot as far as a game is concerned: a view in, one of that view's own
``legal_moves`` out. It does no I/O, and its randomness is injected, so the same view and seed
always give the same move.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from random import Random
from typing import Any, Final

from tricksy.games.texas42.dominoes import parse
from tricksy.games.texas42.house_rules import HouseRules

from ..sampler import DealSampler
from . import bidding
from .heuristics import PLAYOUTS
from .knowledge import read_view
from .rules import DECLARED
from .simulator import play_out
from .tiles import index_of

#: Imagined deals per decision. In tournaments 40 clearly beat 10, and 100 did no better than 40.
DEFAULT_SAMPLES: Final = 40

#: How many times more deals to imagine for a bid or a trump than for a play. Two bids can leave
#: different people playing different contracts, so comparing them is much noisier than comparing
#: two tiles in the same trick, and with too few samples a hopeless hand can look worth bidding.
_BIDDING_FACTOR: Final = 10


def choose(
    view: Mapping[str, Any],
    house_rules: HouseRules,
    rng: Random,
    *,
    samples: int = DEFAULT_SAMPLES,
) -> dict[str, Any]:
    """The move to make, taken from ``view["legal_moves"]``. ``samples`` is the number of deals
    imagined to choose a play; the other choices scale with it."""
    legal: Sequence[dict[str, Any]] = view["legal_moves"]
    if not legal:
        raise ValueError("it is not this seat's turn")
    if len(legal) == 1:
        return legal[0]
    if view["phase"] == "BIDDING":
        if view["pending_bid"] is not None:
            return bidding.answer_proposal(
                view, house_rules, rng, samples=samples * _BIDDING_FACTOR
            )
        return bidding.choose_bid(view, house_rules, rng, samples=samples * _BIDDING_FACTOR)
    if view["phase"] == "DECLARING":
        return bidding.choose_declaration(view, house_rules, rng, samples=samples * _BIDDING_FACTOR)
    return _choose_play(view, house_rules, rng, legal, samples)


def _choose_play(
    view: Mapping[str, Any],
    house_rules: HouseRules,
    rng: Random,
    legal: Sequence[dict[str, Any]],
    samples: int,
) -> dict[str, Any]:
    """Try every legal play against the same sampled deals and keep the one that most often made the
    contract, or set it when defending. Points only separate plays that did equally well at that:
    most for our side, or fewest in a contract that is made by taking nothing."""
    table, knowledge = read_view(view, house_rules)
    assert table is not None
    playout = PLAYOUTS[view["contract"]]
    bid = view["high_bid"]["points"]
    sampler = DealSampler(knowledge)
    plays = [_play_of(move) for move in legal]
    side = knowledge.seat % 2
    declaring = side == table.rules.declarer % 2
    wanted = side if not table.rules.made(0, 0, bid) else 1 - side
    wins, points = [0] * len(plays), [0] * len(plays)
    for _ in range(samples):
        deal = sampler.sample(rng)
        for index, play in enumerate(plays):
            after = table.copy()
            after.play(play)
            hands = list(deal)
            hands[knowledge.seat] &= ~(1 << play % DECLARED)
            finished = play_out(after, hands, playout)
            wins[index] += finished.made(bid) == declaring
            points[index] += finished.points[wanted]
    return legal[max(range(len(plays)), key=lambda index: (wins[index], points[index]))]


def _play_of(move: Mapping[str, Any]) -> int:
    tile = index_of(parse(move["domino"]))
    return tile if move["declared_suit"] is None else tile + DECLARED
