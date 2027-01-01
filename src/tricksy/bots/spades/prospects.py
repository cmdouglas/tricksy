"""How good the end of a hand is: the chance that it leaves of winning the game.

A hand of spades is not simply won or lost. Ten points are worth more near the target than at the
start, a bag costs nothing until it is the tenth, and a side far behind should gamble on a nil that
one far ahead should not. The chance of winning the game is one number that takes in all of that.

The score itself is the engine's own arithmetic, so the rules for it are written once.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from math import exp, sqrt
from typing import Any, Final

from tricksy.games.spades.house_rules import HouseRules
from tricksy.games.spades.scoring import add_result, is_over, score_hand
from tricksy.games.spades.state import Bid, Score, Seat, Team, Trick

#: Points a side makes in a typical hand, which says how many more hands there will be.
_TYPICAL_HAND: Final = 55
#: How far a lead has to go, for each hand to come, to be as good as won about 73% of the time.
_SPREAD: Final = 60


class Prospects:
    """What each way for one hand to end is worth to one side. Remembers its answers, since the
    imagined hands behind a decision mostly end in the same few ways."""

    def __init__(self, view: Mapping[str, Any], config: HouseRules) -> None:
        self._team = Team(view["seat"] % 2)
        self._config = config
        self._before = {team: Score(**view["scores"][team.name.lower()]) for team in Team}
        self._blind = frozenset(bid["seat"] for bid in view["bids"] if bid["blind"])
        self._known: dict[tuple[tuple[int, ...], tuple[int, ...], frozenset[int]], float] = {}

    def after(
        self, bids: Sequence[int], taken: Sequence[int], *, blind: Collection[int] = ()
    ) -> float:
        """The chance of winning the game once the seats have taken this many tricks each. ``blind``
        are seats imagined bidding blind nil, besides those that have."""
        key = tuple(bids), tuple(taken), self._blind.union(blind)
        if key not in self._known:
            tricks = [Trick(winner=seat) for seat in Seat for _ in range(taken[seat])]
            made = [Bid(seat, bids[seat], seat in key[2]) for seat in Seat]
            results = score_hand(made, tricks, self._before, self._config)
            self._known[key] = win_chance(
                {
                    team: add_result(score, results[team], self._config)
                    for team, score in self._before.items()
                },
                self._team,
                self._config,
            )
        return self._known[key]


def win_chance(scores: Mapping[Team, Score], team: Team, config: HouseRules) -> float:
    """``team``'s chance of winning from ``scores``, taking the two sides to play equally well."""
    ours, theirs = scores[team], scores[Team(1 - team)]
    if is_over(scores, config):
        return float(ours.points > theirs.points)
    # A bag is a share of a penalty not yet paid.
    price = config.bag_penalty / config.bags_per_penalty
    lead = ours.points - theirs.points - price * (ours.bags - theirs.bags)
    room = config.points_to_win - max(ours.points, theirs.points)
    if config.losing_score is not None:
        room = min(room, min(ours.points, theirs.points) - config.losing_score)
    hands_left = max(1.0, room / _TYPICAL_HAND)
    return 1 / (1 + exp(-lead / (_SPREAD * sqrt(hands_left))))
