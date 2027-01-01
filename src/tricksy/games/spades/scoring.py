"""What a hand is worth, and when the game is over (DESIGN.md §15.1)."""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from typing import Final

from .house_rules import HouseRules
from .state import Bid, HandResult, Score, Team, Trick, team_of

POINTS_PER_TRICK: Final = 10
NIL_POINTS: Final = 100
BLIND_NIL_POINTS: Final = 200


def score_hand(
    bids: Sequence[Bid],
    tricks: Sequence[Trick],
    before: Mapping[Team, Score],
    config: HouseRules,
) -> dict[Team, HandResult]:
    """What each side made of a hand that has been played out."""
    taken = Counter(trick.winner for trick in tricks)
    results = {}
    for team in Team:
        side = [(bid, taken[bid.bidder]) for bid in bids if team_of(bid.bidder) is team]
        nils = [(bid, won) for bid, won in side if bid.is_nil]
        needed = sum(bid.tricks for bid, _ in side)
        # A failed nil's tricks do not help the partner make their bid. They are bags even if it
        # was missed.
        counted = sum(won for bid, won in side if not bid.is_nil)
        made = counted >= needed
        bags = sum(won for _, won in nils) + (counted - needed if made else 0)
        reached = (before[team].bags + bags) // config.bags_per_penalty
        results[team] = HandResult(
            bid_points=POINTS_PER_TRICK * (needed if made else -needed),
            nil_points=sum(-_worth(bid) if won else _worth(bid) for bid, won in nils),
            bags=bags,
            penalty=-config.bag_penalty * reached,
        )
    return results


def _worth(nil: Bid) -> int:
    return BLIND_NIL_POINTS if nil.blind else NIL_POINTS


def add_result(score: Score, result: HandResult, config: HouseRules) -> Score:
    bags = score.bags + result.bags
    return Score(points=score.points + result.points, bags=bags % config.bags_per_penalty)


def is_over(scores: Mapping[Team, Score], config: HouseRules) -> bool:
    """Whether a side has reached the target or fallen to the losing score. The higher score then
    wins, so level sides play on."""
    points = [score.points for score in scores.values()]
    if len(set(points)) == 1:
        return False
    fallen = config.losing_score is not None and min(points) <= config.losing_score
    return fallen or max(points) >= config.points_to_win
