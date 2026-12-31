"""Measuring one spades policy against another, by the method in ``tests/bots/duel.py``.

Hands are compared by the points they made, and whole games by who won. ``--report`` instead gives
one policy all four seats and says how its bids came out::

    uv run python -m tests.bots.spades.tournament sampled heuristic --deals 400
    uv run python -m tests.bots.spades.tournament sampled heuristic --games 60
    uv run python -m tests.bots.spades.tournament sampled --report --deals 400
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Mapping
from functools import partial
from random import Random
from statistics import fmean
from typing import Any

from tricksy.bots.spades.bidding import likely_bid
from tricksy.bots.spades.heuristics import play_to_the_bids
from tricksy.bots.spades.knowledge import read_view
from tricksy.bots.spades.policy import choose
from tricksy.games.spades.cards import DECK_NAMES
from tricksy.games.spades.game import apply_move, legal_moves, new_game
from tricksy.games.spades.house_rules import HouseRules
from tricksy.games.spades.projection import project
from tricksy.games.spades.state import FinishedHand, GameState, Phase, Team, team_of

from ...games.spades._helpers import PLAYERS
from ..duel import Lead, lead_of, spread

type ViewPolicy = Callable[[Mapping[str, Any], HouseRules, Random], dict[str, Any]]


def play_randomly(view: Mapping[str, Any], config: HouseRules, rng: Random) -> dict[str, Any]:
    """Any card, after a bid a hand might make: a random one of up to 13 would lose by itself."""
    moves: list[dict[str, Any]] = view["legal_moves"]
    return rng.choice([m for m in moves if m["kind"] != "BID" or 1 <= m["tricks"] <= 4])


def play_by_heuristic(view: Mapping[str, Any], config: HouseRules, rng: Random) -> dict[str, Any]:
    """The playouts' own play, and the bid they imagine for others."""
    table, knowledge, _ = read_view(view, config)
    if view["phase"] == "BIDDING":
        bid = likely_bid(table.deck, knowledge.hand, config)
        return next(m for m in view["legal_moves"] if m["tricks"] == bid)
    card = table.deck.names[play_to_the_bids(table, knowledge.hand)]
    return next(m for m in view["legal_moves"] if m["card"] == card)


def sampled(samples: int) -> ViewPolicy:
    return partial(choose, samples=samples)


def take_turn(
    state: GameState, policy: ViewPolicy, rng: Random, *, dealing: Random | None = None
) -> GameState:
    """Let ``policy`` move for the seat to act, showing it that seat's view and nothing else.
    ``dealing`` shuffles the next hand, if this move ends one; otherwise ``rng`` does."""
    assert state.to_act is not None
    actor = PLAYERS[state.to_act]
    view = project(state, actor)
    chosen = view["legal_moves"].index(policy(view, state.config, rng))
    return apply_move(state, legal_moves(state, actor)[chosen], rng=dealing or rng)


def play_hand(ours: ViewPolicy, theirs: ViewPolicy, config: HouseRules, seed: str) -> FinishedHand:
    """One hand from a level score, with ``ours`` as North and South."""
    rng = Random(seed)
    state = new_game(seed, PLAYERS, config, rng=rng)
    while state.last_hand is None:
        assert state.to_act is not None
        policy = ours if team_of(state.to_act) is Team.NORTH_SOUTH else theirs
        state = take_turn(state, policy, rng)
    return state.last_hand


def _points(ours: ViewPolicy, theirs: ViewPolicy, config: HouseRules, seed: str) -> float:
    """What the hand did for North and South, each bag priced at what ten of them cost."""
    results = play_hand(ours, theirs, config, seed).results
    price = config.bag_penalty / config.bags_per_penalty
    net = {team: result.points - price * result.bags for team, result in results.items()}
    # Halved, since the same difference shows again when the policies change sides.
    return (net[Team.NORTH_SOUTH] - net[Team.EAST_WEST]) / 2


def _hand_both_ways(
    first: ViewPolicy, second: ViewPolicy, config: HouseRules, seed: str
) -> tuple[float, float]:
    return _points(first, second, config, seed), _points(second, first, config, seed)


def match(
    first: ViewPolicy,
    second: ViewPolicy,
    *,
    deals: int,
    seed: str = "match",
    config: HouseRules | None = None,
    workers: int = 0,
) -> Lead:
    """Play ``deals`` hands both ways round. The lead is in points a hand."""
    play = partial(_hand_both_ways, first, second, config or HouseRules())
    return lead_of(spread(play, [f"{seed}-{number}" for number in range(deals)], workers))


def _wins_game(ours: ViewPolicy, theirs: ViewPolicy, config: HouseRules, seed: str) -> bool:
    # The engine shuffles with the generator the last play of a hand is given, so the deals get one
    # of their own that nothing else draws from.
    dealing, thinking = Random(seed), Random(f"{seed}-thinking")
    state = new_game(seed, PLAYERS, config, rng=dealing)
    while state.phase is not Phase.GAME_OVER:
        assert state.to_act is not None
        policy = ours if team_of(state.to_act) is Team.NORTH_SOUTH else theirs
        state = take_turn(state, policy, thinking, dealing=dealing)
    return state.scores[Team.NORTH_SOUTH].points > state.scores[Team.EAST_WEST].points


def _game_both_ways(
    first: ViewPolicy, second: ViewPolicy, config: HouseRules, seed: str
) -> tuple[bool, bool]:
    return _wins_game(first, second, config, seed), _wins_game(second, first, config, seed)


def play_games(
    first: ViewPolicy,
    second: ViewPolicy,
    *,
    games: int,
    seed: str = "games",
    config: HouseRules | None = None,
    workers: int = 0,
) -> Lead:
    """Play whole games, each twice with the policies changing sides and the same deals."""
    play = partial(_game_both_ways, first, second, config or HouseRules())
    return lead_of(spread(play, [f"{seed}-{number}" for number in range(games)], workers))


def report(
    policy: ViewPolicy,
    *,
    deals: int,
    seed: str = "report",
    config: HouseRules | None = None,
    workers: int = 0,
) -> dict[str, float]:
    """With ``policy`` in every seat, how its bids came out: averages for a side in a hand, nil left
    out of the tricks, and shares made."""
    play = partial(play_hand, policy, policy, config or HouseRules())
    hands = spread(play, [f"{seed}-{number}" for number in range(deals)], workers)
    sides = []
    nils = []
    for hand in hands:
        taken = [sum(trick.winner == seat for trick in hand.tricks) for seat in range(4)]
        for team in Team:
            mine = [bid for bid in hand.bids if team_of(bid.bidder) is team]
            nils += [taken[bid.bidder] == 0 for bid in mine if bid.is_nil]
            bid = sum(each.tricks for each in mine)
            took = sum(taken[each.bidder] for each in mine if not each.is_nil)
            sides.append((bid, took, hand.results[team].bags))
    contracts = [side for side in sides if side[0]]
    return {
        "bid": fmean(bid for bid, _, _ in contracts),
        "took": fmean(took for _, took, _ in contracts),
        "bags": fmean(bags for _, _, bags in sides),
        "made": fmean(took >= bid for bid, took, _ in contracts),
        "nils a hand": len(nils) / len(hands),
        "nils made": fmean(nils) if nils else 0.0,
    }


_NAMED: dict[str, ViewPolicy] = {
    "random": play_randomly,
    "heuristic": play_by_heuristic,
    "sampled": choose,
}


def _policy(name: str) -> ViewPolicy:
    """``random``, ``heuristic``, ``sampled``, or ``sampled:<n>`` for n samples."""
    if name in _NAMED:
        return _NAMED[name]
    kind, _, samples = name.partition(":")
    if kind != "sampled":
        raise argparse.ArgumentTypeError(f"unknown policy {name!r}")
    return sampled(int(samples))


def main() -> None:
    parser = argparse.ArgumentParser(description="Play one spades policy against another.")
    parser.add_argument("first", type=_policy, help=_policy.__doc__)
    parser.add_argument("second", type=_policy, nargs="?", default="heuristic")
    parser.add_argument("--deals", type=int, default=400)
    parser.add_argument("--games", type=int, help="play this many whole games each way instead")
    parser.add_argument("--report", action="store_true", help="say how the bids of FIRST come out")
    parser.add_argument("--deck", choices=DECK_NAMES, default="standard")
    parser.add_argument("--seed", default="match")
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    config = HouseRules(deck=args.deck)
    if args.report:
        found = report(args.first, deals=args.deals, config=config, workers=args.workers)
        for name, value in found.items():
            print(f"{name:12} {value:.2f}")
    elif args.games:
        result = play_games(
            args.first,
            args.second,
            games=args.games,
            seed=args.seed,
            config=config,
            workers=args.workers,
        )
        print(
            f"{result.count} games each way: first wins {result.first:.0%}, second wins "
            f"{result.second:.0%}, lead {result.lead:+.0%} +/- {result.margin:.0%}"
        )
    else:
        result = match(
            args.first,
            args.second,
            deals=args.deals,
            seed=args.seed,
            config=config,
            workers=args.workers,
        )
        print(
            f"{result.count} deals each way: {result.lead:+.1f} +/- {result.margin:.1f} "
            "points a hand"
        )


if __name__ == "__main__":
    main()
