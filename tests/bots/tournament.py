"""Measuring one policy against another (ROADMAP.md 6.3).

Every deal is played twice, with the policies swapping sides in between, so luck of the deal cancels
and what is left is the difference between them. Games run through the real engine and each policy
is given only its seat's projected view, as it would be over the API. That use of the engine is why
this lives with the tests: ``tricksy.bots`` may not import it.

Short matches run in the ordinary suite. For a longer one::

    uv run python -m tests.bots.tournament sampled heuristic --deals 1000
    uv run python -m tests.bots.tournament sampled heuristic --contract nello --deals 300
    uv run python -m tests.bots.tournament sampled estimate --auction --cards sampled:16
    uv run python -m tests.bots.tournament sampled points --games 200 --cards sampled:16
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

from tricksy.bots.texas42.bidding import _rules, _suits, estimate
from tricksy.bots.texas42.heuristics import PLAYOUTS
from tricksy.bots.texas42.knowledge import read_view
from tricksy.bots.texas42.policy import _play_of, choose
from tricksy.bots.texas42.rules import hand_rules
from tricksy.bots.texas42.simulator import Table, play_out
from tricksy.bots.texas42.tiles import mask_of
from tricksy.games.texas42.bidding import highest_bid
from tricksy.games.texas42.contracts import available
from tricksy.games.texas42.contracts import get as get_contract
from tricksy.games.texas42.dominoes import FULL_SET, Domino, parse
from tricksy.games.texas42.errors import IllegalMove
from tricksy.games.texas42.game import apply_move, legal_moves, new_game
from tricksy.games.texas42.house_rules import STANDARD_CONTRACT, HouseRules
from tricksy.games.texas42.moves import ConfirmBid, DeclareContract, Move, Pass, PlaceBid
from tricksy.games.texas42.projection import project
from tricksy.games.texas42.state import Bid, GameState, Phase, Seat, Team, team_of
from tricksy.games.texas42.suits import NUMBER_SUITS, Suit

from ..games.texas42._helpers import PLAYERS, deal, make_game, player_of

type ViewPolicy = Callable[[Mapping[str, Any], HouseRules, Random], dict[str, Any]]


def play_randomly(view: Mapping[str, Any], config: HouseRules, rng: Random) -> dict[str, Any]:
    """Any legal move. The baseline everything has to beat, and never a bot anyone meets."""
    choice: dict[str, Any] = rng.choice(view["legal_moves"])
    return choice


def play_by_heuristic(view: Mapping[str, Any], config: HouseRules, rng: Random) -> dict[str, Any]:
    """The playouts' own play, and for trump whatever the rule of thumb likes best."""
    if view["phase"] == "DECLARING":
        return bid_by_estimate(view, config, rng)
    table, knowledge = read_view(view, config)
    assert table is not None
    play = PLAYOUTS[view["contract"]](table, knowledge.hand)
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
        contract = view["contract"] or STANDARD_CONTRACT
        return next(m for m in moves if (m["contract"], m["trump"]) == (contract, trump.value))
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


def bid_points_only(view: Mapping[str, Any], config: HouseRules, rng: Random) -> dict[str, Any]:
    """The bot as it was before it could bid the special contracts itself."""
    if view["phase"] == "BIDDING" and view["pending_bid"] is None:
        moves = [m for m in view["legal_moves"] if m["kind"] == "PASS" or m["points"] is not None]
        view = {**view, "legal_moves": moves}
    return choose(view, config, rng)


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
    #: How often the second policy wins when it holds all four seats. Against that, ``first`` shows
    #: what the first policy adds as declarer and ``second`` what it adds in defence.
    second_alone: float | None = None

    def __str__(self) -> str:
        text = (
            f"{self.deals} deals: first wins {self.first:.1%}, second wins {self.second:.1%}, "
            f"lead {self.lead:+.1%} +/- {self.margin:.1%}"
        )
        if self.second_alone is None:
            return text
        declaring, defending = self.first - self.second_alone, self.second_alone - self.second
        return f"{text} ({declaring:+.1%} declaring, {defending:+.1%} defending)"


def match(
    first: ViewPolicy,
    second: ViewPolicy,
    *,
    deals: int,
    seed: str = "match",
    config: HouseRules | None = None,
    contract: str = STANDARD_CONTRACT,
    auction: bool = False,
    cards: ViewPolicy | None = None,
    workers: int = 0,
) -> Result:
    """Play ``deals`` deals both ways round. Without ``auction``, ``contract`` has already been bid
    and only what follows is measured; with it, the policies bid for the hand first. ``cards`` then
    plays every seat's tiles, so that only the bidding differs. ``workers`` spreads the deals over
    that many processes and does not change the result."""
    play = partial(_both_ways, first, second, config or HouseRules(), contract, auction, cards)
    seeds = [f"{seed}-{number}" for number in range(deals)]
    if workers:
        with ProcessPoolExecutor(workers) as pool:
            won = list(pool.map(play, seeds, chunksize=8))
    else:
        won = [play(seed) for seed in seeds]
    differences = [a - b for a, b, _ in won]
    return Result(
        deals=deals,
        first=fmean(a for a, _, _ in won),
        second=fmean(b for _, b, _ in won),
        lead=fmean(differences),
        margin=1.96 * stdev(differences) / sqrt(deals),
        second_alone=None if auction else fmean(c for _, _, c in won),
    )


def _both_ways(
    first: ViewPolicy,
    second: ViewPolicy,
    config: HouseRules,
    contract: str,
    auction: bool,
    cards: ViewPolicy | None,
    seed: str,
) -> tuple[bool, bool, bool]:
    """Whether each policy won the hand from the same side of the table, and whether the second did
    against itself."""
    rng = Random(seed)
    if auction:
        start = make_game(
            deal(rng.getrandbits(32)), config=config, dealer=Seat(rng.randrange(len(Seat)))
        )
        side = Team.NORTH_SOUTH
    else:
        start = _biddable_hand(contract, config, rng)
        assert start.hand is not None and start.hand.declarer is not None
        side = team_of(start.hand.declarer)
    return (
        _wins_hand(start, side, first, second, cards, seed),
        _wins_hand(start, side, second, first, cards, seed),
        not auction and _wins_hand(start, side, second, second, cards, seed),
    )


def _biddable_hand(contract: str, config: HouseRules, rng: Random) -> GameState:
    """A hand somebody would really bid ``contract`` on. Dealt afresh until one turns up, so matches
    are not decided by hands nobody would play. For 30 that is four or more of a suit with its
    double; for a special contract, a hand the heuristic makes at least half the time."""
    while True:
        hands = deal(rng.getrandbits(32))
        for seat in Seat:
            if contract != STANDARD_CONTRACT:
                if _is_promising(contract, seat, hands[seat], config, rng):
                    dealer = Seat((seat + 3) % 4)
                    settled = _bid_contract(
                        make_game(hands, config=config, dealer=dealer), contract
                    )
                    if settled is not None:
                        return settled
                continue
            trump = _good_trump(hands[seat])
            if trump is not None:
                return _bid_thirty(make_game(hands, config=config), seat, trump)


def _bid_contract(state: GameState, contract: str) -> GameState:
    """Have the first seat bid ``contract`` as cheaply as it may, and everyone else let it."""
    assert state.to_act is not None
    bidder = state.to_act
    named = contract if get_contract(contract).requires_partner_confirmation() else None
    # As cheaply as this contract may be bid, which a bid that does not name it cannot say.
    lowest = state.config.options_for(contract, get_contract(contract).option_defaults())
    bid = next(
        move
        for move in legal_moves(state, player_of(state.to_act))
        if isinstance(move, PlaceBid)
        and move.contract == named
        and move.marks == lowest["minimum_marks"]
    )
    state = apply_move(state, bid, rng=Random(0))
    while state.phase is Phase.BIDDING:
        assert state.to_act is not None and state.hand is not None
        actor = player_of(state.to_act)
        agree = ConfirmBid(actor=actor, accept=True)
        move: Move = agree if state.hand.pending_bid is not None else Pass(actor=actor)
        state = apply_move(state, move, rng=Random(0))
    if state.hand is not None and state.hand.contract is None:
        name = DeclareContract(actor=player_of(bidder), contract=contract)
        state = apply_move(state, name, rng=Random(0))
    return state


def _is_promising(
    contract: str, seat: Seat, hand: tuple[Domino, ...], config: HouseRules, rng: Random
) -> bool:
    """Whether the heuristic makes ``contract`` at least half the time over random deals of the
    tiles this hand does not hold. A hand that fails at the first attempt is dropped at once, since
    most of the time goes on turning bad ones away."""
    try:
        get_contract(contract).validate_bid(Bid(seat, contract=contract, marks=7), hand, config)
    except IllegalMove:
        return False
    others = [domino for domino in FULL_SET if domino not in hand]
    names_trump = get_contract(contract).requires_declaration()
    made = 0
    for tried in range(1, 21):
        rng.shuffle(others)
        masks = [mask_of(others[7 * i : 7 * i + 7]) for i in range(3)]
        masks.insert(seat, mask_of(hand))
        partner = (seat + 2) % 4
        trump = _best_guess(masks[partner], partner, config) if names_trump else None
        table = Table(hand_rules(contract, trump, seat, config))
        made += play_out(table, masks, PLAYOUTS[contract]).made(None)
        if tried - made > 10 or made == 0:
            return False
    return made >= 10


def _best_guess(hand: int, seat: int, config: HouseRules) -> Suit:
    return max(_suits(config), key=lambda suit: estimate(_rules(suit, seat, config), hand))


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


def play_games(
    first: ViewPolicy,
    second: ViewPolicy,
    *,
    games: int,
    seed: str = "games",
    config: HouseRules | None = None,
    cards: ViewPolicy | None = None,
    workers: int = 0,
) -> Result:
    """Play whole games, each twice with the policies changing sides. The same deals come up in the
    same order both times, so for as long as the two bid alike their games are alike too."""
    play = partial(_game_both_ways, first, second, config or HouseRules(), cards)
    seeds = [f"{seed}-{number}" for number in range(games)]
    if workers:
        with ProcessPoolExecutor(workers) as pool:
            won = list(pool.map(play, seeds, chunksize=1))
    else:
        won = [play(seed) for seed in seeds]
    differences = [a - b for a, b in won]
    return Result(
        deals=games,
        first=fmean(a for a, _ in won),
        second=fmean(b for _, b in won),
        lead=fmean(differences),
        margin=1.96 * stdev(differences) / sqrt(games),
    )


def _game_both_ways(
    first: ViewPolicy, second: ViewPolicy, config: HouseRules, cards: ViewPolicy | None, seed: str
) -> tuple[bool, bool]:
    return (
        _wins_game(first, second, config, cards, seed),
        _wins_game(second, first, config, cards, seed),
    )


def _wins_game(
    ours: ViewPolicy, theirs: ViewPolicy, config: HouseRules, cards: ViewPolicy | None, seed: str
) -> bool:
    """Whether ``ours``, sitting North and South, wins a game."""
    # The engine shuffles with the generator the last play of a hand is given, so the deals get one
    # of their own that nothing else draws from.
    dealing, thinking = Random(seed), Random(f"{seed}-thinking")
    state = new_game(seed, PLAYERS, config, rng=dealing)
    while state.phase is not Phase.GAME_OVER:
        assert state.to_act is not None
        policy = ours if team_of(state.to_act) is Team.NORTH_SOUTH else theirs
        if state.phase is Phase.PLAYING:
            policy = cards or policy
        state = take_turn(state, policy, thinking, dealing=dealing)
    return state.marks[Team.NORTH_SOUTH] >= config.marks_to_win


def take_turn(
    state: GameState, policy: ViewPolicy, rng: Random, *, dealing: Random | None = None
) -> GameState:
    """Let ``policy`` move for the seat to act, showing it that seat's view and nothing else.
    ``dealing`` shuffles the next hand, if this move ends one; otherwise ``rng`` does."""
    assert state.to_act is not None
    actor = player_of(state.to_act)
    view = project(state, actor)
    chosen = view["legal_moves"].index(policy(view, state.config, rng))
    return apply_move(state, legal_moves(state, actor)[chosen], rng=dealing or rng)


def bids_made(
    policy: ViewPolicy,
    cards: ViewPolicy,
    *,
    deals: int,
    seed: str = "bids",
    config: HouseRules | None = None,
    workers: int = 0,
) -> dict[str, tuple[int, float]]:
    """With ``policy`` bidding in all four seats, how many contracts were bid at each level and what
    share were made. A bidder worth trusting makes well over half of those it chose to bid."""
    play = partial(_bid_made, policy, cards, config or HouseRules())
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


def _bid_made(
    policy: ViewPolicy, cards: ViewPolicy, config: HouseRules, seed: str
) -> tuple[str, bool]:
    rng = Random(seed)
    state = make_game(
        deal(rng.getrandbits(32)), config=config, dealer=Seat(rng.randrange(len(Seat)))
    )
    while state.phase is not Phase.PLAYING:
        state = take_turn(state, policy, rng)
    hand = state.hand
    assert hand is not None and hand.declarer is not None
    side = team_of(hand.declarer)
    bid = highest_bid(hand.bids)
    assert bid is not None
    if hand.declarer == hand.dealer and sum(not bid.is_pass for bid in hand.bids) == 1:
        label = f"dealer, after three passes, {bid.contract or bid.points}"
    else:
        label = f"bid {bid.points}" if bid.marks is None else f"{bid.contract}, {bid.marks} marks"
    return label, _wins_hand(state, side, cards, cards, None, seed)


_NAMED: dict[str, ViewPolicy] = {
    "random": play_randomly,
    "heuristic": play_by_heuristic,
    "estimate": bid_by_estimate,
    "points": bid_points_only,
}


def _policy(name: str) -> ViewPolicy:
    """``random``, ``heuristic``, ``estimate``, ``points``, ``sampled``, or ``sampled:<n>`` for n
    samples."""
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
    parser.add_argument("--contract", choices=available(), default=STANDARD_CONTRACT)
    parser.add_argument("--auction", action="store_true", help="bid for each hand as well")
    parser.add_argument(
        "--cards", type=_policy, help="one policy to play every seat's tiles, to compare bidding"
    )
    parser.add_argument("--seed", default="match")
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument(
        "--bids-made", action="store_true", help="instead, report how often FIRST makes its bids"
    )
    parser.add_argument(
        "--games", type=int, help="play this many whole games each way instead of single hands"
    )
    args = parser.parse_args()
    config = HouseRules(enabled_contracts=frozenset(available()))
    if args.bids_made:
        report = bids_made(
            args.first,
            args.cards or args.first,
            deals=args.deals,
            config=config,
            workers=args.workers,
        )
        for label, (count, share) in report.items():
            print(f"{label:36}{count:5} hands  {share:.0%} made")
        return
    if args.games:
        print(
            play_games(
                args.first,
                args.second,
                games=args.games,
                seed=args.seed,
                config=config,
                cards=args.cards,
                workers=args.workers,
            )
        )
        return
    print(
        match(
            args.first,
            args.second,
            deals=args.deals,
            seed=args.seed,
            config=config,
            contract=args.contract,
            auction=args.auction,
            cards=args.cards,
            workers=args.workers,
        )
    )


if __name__ == "__main__":
    main()
