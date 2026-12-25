"""Measuring one policy against another (ROADMAP.md 6.3).

Every deal is played twice, with the policies swapping sides in between, so luck of the deal cancels
and what is left is the difference between them. Games run through the real engine and each policy
is given only its seat's projected view, as it would be over the API. That use of the engine is why
this lives with the tests: ``tricksy.bots`` may not import it.

Short matches run in the ordinary suite. For a longer one::

    uv run python -m tests.bots.tournament sampled heuristic --deals 1000
    uv run python -m tests.bots.tournament sampled estimate --auction --cards sampled:16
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

from tricksy.bots.bidding import _rules, _suits, estimate
from tricksy.bots.heuristics import standard
from tricksy.bots.knowledge import read_view
from tricksy.bots.policy import _play_of, choose
from tricksy.bots.tiles import mask_of
from tricksy.games.texas42.dominoes import Domino, parse
from tricksy.games.texas42.game import apply_move, legal_moves
from tricksy.games.texas42.house_rules import HouseRules
from tricksy.games.texas42.moves import DeclareContract, Move, Pass, PlaceBid
from tricksy.games.texas42.projection import project
from tricksy.games.texas42.state import GameState, Phase, Seat, Team, team_of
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


def bid_by_estimate(view: Mapping[str, Any], config: HouseRules, rng: Random) -> dict[str, Any]:
    """Bid as a rule of thumb would, then play like the bot: go one higher than an opponent while
    the hand looks worth it, and never over a partner."""
    if view["phase"] == "PLAYING":
        return choose(view, config, rng)
    seat = view["seat"]
    hand = mask_of(parse(text) for text in view["hand"])
    worth = {suit: estimate(_rules(suit, seat, config), hand) for suit in _suits(config)}
    trump = max(worth, key=worth.__getitem__)
    moves: list[dict[str, Any]] = view["legal_moves"]
    if view["phase"] == "DECLARING":
        return next(move for move in moves if move["trump"] == trump.value)
    high = view["high_bid"]
    passes = [move for move in moves if move["kind"] == "PASS"]
    bids = [move for move in moves if move["kind"] == "BID" and move["points"] is not None]
    if passes and (
        not bids
        or worth[trump] < bids[0]["points"]
        or (high is not None and high["seat"] % 2 == seat % 2)
    ):
        return passes[0]
    return bids[0]


def sampled(samples: int) -> ViewPolicy:
    return partial(choose, samples=samples)


@dataclass(frozen=True, slots=True)
class Result:
    """How often each policy won the hand from the same seats, over the same deals: as the declaring
    side when the contract was already settled, or as North and South when it was bid for."""

    deals: int
    first: float
    second: float
    #: ``first - second``, and the half-width of its 95% confidence interval.
    lead: float
    margin: float

    def __str__(self) -> str:
        return (
            f"{self.deals} deals: first wins {self.first:.1%}, second wins {self.second:.1%}, "
            f"lead {self.lead:+.1%} +/- {self.margin:.1%}"
        )


def match(
    first: ViewPolicy,
    second: ViewPolicy,
    *,
    deals: int,
    seed: str = "match",
    config: HouseRules | None = None,
    auction: bool = False,
    cards: ViewPolicy | None = None,
    workers: int = 0,
) -> Result:
    """Play ``deals`` deals both ways round. Without ``auction`` a contract is already settled and
    only play is measured; with it, the policies bid for the hand first. ``cards`` then plays every
    seat's tiles, so that only the bidding differs. ``workers`` spreads the deals over that many
    processes and does not change the result."""
    play = partial(_both_ways, first, second, config or HouseRules(), auction, cards)
    seeds = [f"{seed}-{number}" for number in range(deals)]
    if workers:
        with ProcessPoolExecutor(workers) as pool:
            won = list(pool.map(play, seeds, chunksize=8))
    else:
        won = [play(seed) for seed in seeds]
    differences = [a - b for a, b in won]
    return Result(
        deals=deals,
        first=fmean(a for a, _ in won),
        second=fmean(b for _, b in won),
        lead=fmean(differences),
        margin=1.96 * stdev(differences) / sqrt(deals),
    )


def _both_ways(
    first: ViewPolicy,
    second: ViewPolicy,
    config: HouseRules,
    auction: bool,
    cards: ViewPolicy | None,
    seed: str,
) -> tuple[bool, bool]:
    """Whether each policy won the hand from the same side of the table."""
    rng = Random(seed)
    if auction:
        start = make_game(
            deal(rng.getrandbits(32)), config=config, dealer=Seat(rng.randrange(len(Seat)))
        )
        side = Team.NORTH_SOUTH
    else:
        start = _biddable_hand(config, rng)
        assert start.hand is not None and start.hand.declarer is not None
        side = team_of(start.hand.declarer)
    return (
        _wins_hand(start, side, first, second, cards, seed),
        _wins_hand(start, side, second, first, cards, seed),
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


def _wins_hand(
    state: GameState,
    side: Team,
    holding_it: ViewPolicy,
    against: ViewPolicy,
    cards: ViewPolicy | None,
    seed: str,
) -> bool:
    """Play the hand out with ``holding_it`` in both of ``side``'s seats."""
    before = dict(state.marks)
    # Separate streams, so that two auctions reaching the same contract are followed by the same
    # play and cancel out exactly, however much randomness each used on the way.
    bidding, playing = Random(seed), Random(seed)
    while state.marks == before:
        assert state.to_act is not None
        policy = holding_it if team_of(state.to_act) == side else against
        if state.phase is Phase.PLAYING:
            state = take_turn(state, cards or policy, playing)
        else:
            state = take_turn(state, policy, bidding)
    return state.marks[side] > before[side]


def take_turn(state: GameState, policy: ViewPolicy, rng: Random) -> GameState:
    """Let ``policy`` move for the seat to act, showing it that seat's view and nothing else."""
    assert state.to_act is not None
    actor = player_of(state.to_act)
    view = project(state, actor)
    chosen = view["legal_moves"].index(policy(view, state.config, rng))
    return apply_move(state, legal_moves(state, actor)[chosen], rng=rng)


def bids_made(
    policy: ViewPolicy, cards: ViewPolicy, *, deals: int, seed: str = "bids", workers: int = 0
) -> dict[str, tuple[int, float]]:
    """With ``policy`` bidding in all four seats, how many contracts were bid at each level and what
    share were made. A bidder worth trusting makes well over half of those it chose to bid."""
    play = partial(_bid_made, policy, cards)
    seeds = [f"{seed}-{number}" for number in range(deals)]
    if workers:
        with ProcessPoolExecutor(workers) as pool:
            hands = list(pool.map(play, seeds, chunksize=8))
    else:
        hands = [play(seed) for seed in seeds]
    grouped: dict[str, list[bool]] = {}
    for label, made in hands:
        grouped.setdefault(label, []).append(made)
    return {label: (len(made), fmean(made)) for label, made in sorted(grouped.items())}


def _bid_made(policy: ViewPolicy, cards: ViewPolicy, seed: str) -> tuple[str, bool]:
    rng = Random(seed)
    state = make_game(deal(rng.getrandbits(32)), dealer=Seat(rng.randrange(len(Seat))))
    while state.phase is not Phase.PLAYING:
        state = take_turn(state, policy, rng)
    hand = state.hand
    assert hand is not None and hand.declarer is not None
    side = team_of(hand.declarer)
    bids = [bid.points for bid in hand.bids if bid.points is not None]
    forced = len(bids) == 1 and hand.declarer == hand.dealer
    label = "dealer, after three passes" if forced else f"bid {max(bids)}"
    return label, _wins_hand(state, side, cards, cards, None, seed)


_NAMED: dict[str, ViewPolicy] = {
    "random": play_randomly,
    "heuristic": play_by_heuristic,
    "estimate": bid_by_estimate,
}


def _policy(name: str) -> ViewPolicy:
    """``random``, ``heuristic``, ``estimate``, ``sampled``, or ``sampled:<n>`` for n samples."""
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
    parser.add_argument("--auction", action="store_true", help="bid for each hand as well")
    parser.add_argument(
        "--cards", type=_policy, help="one policy to play every seat's tiles, to compare bidding"
    )
    parser.add_argument("--seed", default="match")
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument(
        "--bids-made", action="store_true", help="instead, report how often FIRST makes its bids"
    )
    args = parser.parse_args()
    if args.bids_made:
        report = bids_made(
            args.first, args.cards or args.first, deals=args.deals, workers=args.workers
        )
        for label, (count, share) in report.items():
            print(f"{label:28}{count:5} hands  {share:.0%} made")
        return
    print(
        match(
            args.first,
            args.second,
            deals=args.deals,
            seed=args.seed,
            auction=args.auction,
            cards=args.cards,
            workers=args.workers,
        )
    )


if __name__ == "__main__":
    main()
