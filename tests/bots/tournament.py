"""Measuring one policy against another (ROADMAP.md 6.3).

Every deal is played twice under the same contract, once with each policy on the declaring side, so
luck of the deal cancels and what is left is the difference in play. Games run through the real
engine and each policy is given only its seat's projected view, as it would be over the API. That
use of the engine is why this lives with the tests: ``tricksy.bots`` may not import it.

A short match runs in the ordinary suite (``test_policy.py``). For a longer one::

    uv run python -m tests.bots.tournament sampled heuristic --deals 1000
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Mapping
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from functools import partial
from math import sqrt
from random import Random
from statistics import fmean, stdev
from typing import Any

from tricksy.bots.heuristics import standard
from tricksy.bots.knowledge import read_view
from tricksy.bots.policy import _play_of, choose
from tricksy.games.texas42.dominoes import Domino
from tricksy.games.texas42.game import apply_move, legal_moves
from tricksy.games.texas42.house_rules import HouseRules
from tricksy.games.texas42.moves import DeclareContract, Move, Pass, PlaceBid
from tricksy.games.texas42.projection import project
from tricksy.games.texas42.state import GameState, Phase, Seat, team_of
from tricksy.games.texas42.suits import NUMBER_SUITS, Suit

from ..games.texas42._helpers import deal, make_game, player_of

type ViewPolicy = Callable[[Mapping[str, Any], HouseRules, Random], dict[str, Any]]


def play_randomly(view: Mapping[str, Any], config: HouseRules, rng: Random) -> dict[str, Any]:
    """Any legal move. The baseline everything has to beat, and never a bot anyone meets."""
    choice: dict[str, Any] = rng.choice(view["legal_moves"])
    return choice


def play_by_heuristic(view: Mapping[str, Any], config: HouseRules, rng: Random) -> dict[str, Any]:
    table, knowledge = read_view(view, config)
    assert table is not None
    play = standard(table, knowledge.hand)
    return next(move for move in view["legal_moves"] if _play_of(move) == play)


def sampled(samples: int) -> ViewPolicy:
    return partial(choose, samples=samples)


@dataclass(frozen=True, slots=True)
class Result:
    """How often each policy made the contract when declaring, over the same deals."""

    deals: int
    first: float
    second: float
    #: ``first - second``, and the half-width of its 95% confidence interval.
    lead: float
    margin: float

    def __str__(self) -> str:
        return (
            f"{self.deals} deals: first makes {self.first:.1%}, second makes {self.second:.1%}, "
            f"lead {self.lead:+.1%} +/- {self.margin:.1%}"
        )


def match(
    first: ViewPolicy,
    second: ViewPolicy,
    *,
    deals: int,
    seed: str = "match",
    config: HouseRules | None = None,
    workers: int = 0,
) -> Result:
    """Play ``deals`` deals both ways round. ``workers`` spreads them over that many processes and
    does not change the result."""
    play = partial(_both_ways, first, second, config or HouseRules())
    seeds = [f"{seed}-{number}" for number in range(deals)]
    if workers:
        with ProcessPoolExecutor(workers) as pool:
            made = list(pool.map(play, seeds, chunksize=8))
    else:
        made = [play(seed) for seed in seeds]
    differences = [a - b for a, b in made]
    return Result(
        deals=deals,
        first=fmean(a for a, _ in made),
        second=fmean(b for _, b in made),
        lead=fmean(differences),
        margin=1.96 * stdev(differences) / sqrt(deals),
    )


def _both_ways(
    first: ViewPolicy, second: ViewPolicy, config: HouseRules, seed: str
) -> tuple[bool, bool]:
    start = _biddable_hand(config, Random(seed))
    return (
        _declarer_makes_it(start, first, second, Random(seed)),
        _declarer_makes_it(start, second, first, Random(seed)),
    )


def _biddable_hand(config: HouseRules, rng: Random) -> GameState:
    """A hand somebody would really bid 30 on: four or more of a suit with its double. Dealt afresh
    until one turns up, so matches are not decided by hands nobody would play."""
    while True:
        hands = deal(rng.getrandbits(32))
        for seat in Seat:
            trump = _good_trump(hands[seat])
            if trump is not None:
                return _bid_thirty(make_game(hands, config=config), seat, trump)


def _good_trump(hand: tuple[Domino, ...]) -> Suit | None:
    for suit in NUMBER_SUITS:
        members = [domino for domino in hand if suit in domino.ends]
        if len(members) >= 4 and any(domino.is_double for domino in members):
            return suit
    return None


def _bid_thirty(state: GameState, declarer: Seat, trump: Suit) -> GameState:
    while state.phase is not Phase.PLAYING:
        assert state.to_act is not None
        actor = player_of(state.to_act)
        move: Move
        if state.phase is Phase.DECLARING:
            move = DeclareContract(actor=actor, trump=trump)
        elif state.to_act == declarer:
            move = PlaceBid(actor=actor, points=30)
        else:
            move = Pass(actor=actor)
        state = apply_move(state, move, rng=Random(0))
    return state


def _declarer_makes_it(
    state: GameState, declaring: ViewPolicy, defending: ViewPolicy, rng: Random
) -> bool:
    assert state.hand is not None and state.hand.declarer is not None
    team = team_of(state.hand.declarer)
    before = state.marks[team]
    while state.phase is Phase.PLAYING:
        assert state.to_act is not None
        actor = player_of(state.to_act)
        view = project(state, actor)
        policy = declaring if team_of(state.to_act) == team else defending
        chosen = view["legal_moves"].index(policy(view, state.config, rng))
        state = apply_move(state, legal_moves(state, actor)[chosen], rng=rng)
    return state.marks[team] > before


_NAMED: dict[str, ViewPolicy] = {"random": play_randomly, "heuristic": play_by_heuristic}


def _policy(name: str) -> ViewPolicy:
    """``random``, ``heuristic``, ``sampled``, or ``sampled:<n>`` for a number of samples."""
    if name in _NAMED:
        return _NAMED[name]
    kind, _, samples = name.partition(":")
    if kind != "sampled":
        raise argparse.ArgumentTypeError(f"unknown policy {name!r}")
    return sampled(int(samples)) if samples else choose


def main() -> None:
    parser = argparse.ArgumentParser(description="Play one bot policy against another.")
    parser.add_argument("first", type=_policy, help=_policy.__doc__)
    parser.add_argument("second", type=_policy)
    parser.add_argument("--deals", type=int, default=500)
    parser.add_argument("--seed", default="match")
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    print(match(args.first, args.second, deals=args.deals, seed=args.seed, workers=args.workers))


if __name__ == "__main__":
    main()
