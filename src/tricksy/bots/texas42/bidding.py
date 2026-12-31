"""Bidding, naming the contract and its trump, and answering a partner's plunge (DESIGN.md §13.2).

Every bid, and passing, is tried against the same sampled deals. For each deal the rest of the
auction is imagined, the winner plays the hand out, and the choice that leaves our side the best
chance of winning the *game* is made. While every hand in sight is worth one mark that is simply the
choice that wins the hand most often; it matters once a special contract stakes more.

Imagining the auction needs a guess at what the others would bid on the hands they were dealt.
:func:`estimate` is that guess: too rough to bid our own hand on, but quick, and right on average.
A bid in marks does not say what it is for, so each is weighed once for every contract we might play
if it won, and :func:`choose_declaration` decides again once it has.

The others are imagined bidding points only. A mark bid somebody has really made is not played out,
because the sampled deals do not know what it says about the hand behind it: see
:data:`_BELIEVED`.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from functools import lru_cache
from random import Random
from typing import Any, NamedTuple

from tricksy.games.texas42.contracts import get as get_contract
from tricksy.games.texas42.dominoes import Domino, parse
from tricksy.games.texas42.errors import IllegalMove
from tricksy.games.texas42.house_rules import STANDARD_CONTRACT, HouseRules
from tricksy.games.texas42.scoring import MAX_HAND_POINTS, MINIMUM_BID
from tricksy.games.texas42.state import Bid, Seat
from tricksy.games.texas42.suits import NUMBER_SUITS, Suit

from ..sampler import DealSampler
from .heuristics import PLAYOUTS
from .knowledge import read_view
from .rules import HandRules, hand_rules
from .simulator import Table, play_out
from .tiles import ALL_TILES, COUNTS, tiles_in

#: How many of our own suits are worth trying as trump, best guesses first.
_TRUMPS_TRIED = 3

#: How often we must expect to make a bid before considering it. Bluffing a weak hand to push the
#: opponents higher can look worth it on paper, but a partner takes a bid at its word, and in
#: tournaments ruling it out cost nothing.
_HONEST = 0.5

#: How often to expect somebody else's mark bid to be made. They have seen their hand and we have
#: not: dealt at random, a partner's nello looks hopeless and well worth bidding over.
_BELIEVED = 0.65

#: How often our trumps must take all 42 points before we bid marks on them instead of points. It
#: wins no more often. It is so that the table cannot take a bot's mark bid to mean nello.
_CERTAIN = 0.7


class _Standing(NamedTuple):
    """The bid winning an auction, and whose it is. Exactly one of ``points`` and ``marks`` is set,
    as on the engine's own ``Bid``. ``contract`` is what it is for, if we know: always, for a bid of
    our own that we are weighing up."""

    seat: int
    points: int | None = None
    marks: int | None = None
    contract: str | None = None


def _standing(view: Mapping[str, Any]) -> _Standing | None:
    high = view["high_bid"]
    if high is None:
        return None
    return _Standing(high["seat"], high["points"], high["marks"], high["contract"])


def estimate(rules: HandRules, hand: int) -> float:
    """Roughly the points a declarer holding ``hand`` takes with ``rules``'s trump.

    Fitted by least squares to thousands of played-out hands, then rounded. It is typically three or
    four points out either way on a single deal's average, under either doubles rule.
    """
    hidden = ALL_TILES & ~hand
    trumps = hand & rules.trumps
    unbeatable = 0
    safe_count = 0
    for tile in tiles_in(trumps):
        unbeatable += not rules.leads[tile].beaten_by[tile] & hidden
        safe_count += COUNTS[tile]
    winners = 0
    for tile in tiles_in(hand & ~rules.trumps):
        lead = rules.leads[tile]
        if not lead.beaten_by[tile] & lead.follow & hidden:
            winners += 1
            safe_count += COUNTS[tile]
    return 12 + 3 * trumps.bit_count() + 1.75 * unbeatable + 3 * winners + safe_count / 4


def choose_declaration(
    view: Mapping[str, Any], config: HouseRules, rng: Random, *, samples: int
) -> dict[str, Any]:
    """The contract and trump that most often make the bid already won, whether it is ours or the
    plunge or splash of a partner who has left the trump to us."""
    legal: Sequence[dict[str, Any]] = view["legal_moves"]
    _, knowledge = read_view(view, config)
    sampler = DealSampler(knowledge)
    deals = [sampler.sample(rng) for _ in range(samples)]
    bid, declarer = view["high_bid"]["points"], Seat(view["declarer"])

    def worth(move: Mapping[str, Any]) -> tuple[int, int]:
        contract, trump = move["contract"], move["trump"]
        if trump is None and get_contract(contract).requires_declaration():
            # Our partner would name it, having seen a hand we have not.
            imagined = [
                _Imagined(deal, knowledge.seat, (), _suits(config), config) for deal in deals
            ]
            return sum(deal.makes_special(contract) for deal in imagined), 0
        suit = None if trump is None else Suit(trump)
        return _record(hand_rules(contract, suit, declarer, config), deals, bid)

    return max(legal, key=worth)


def answer_proposal(
    view: Mapping[str, Any], config: HouseRules, rng: Random, *, samples: int
) -> dict[str, Any]:
    """Accept a partner's proposal if that gives us the better chance of winning the game.

    Accepting stakes the marks proposed on our making it with the trump we would name. Declining
    puts the auction back where it was, partner to bid, normally for a single mark.
    """
    _, knowledge = read_view(view, config)
    seat, proposal = knowledge.seat, view["pending_bid"]
    sampler = DealSampler(knowledge)
    deals = [sampler.sample(rng) for _ in range(samples)]
    suits = _suits(config)
    made = max(
        _record(hand_rules(proposal["contract"], suit, Seat(proposal["seat"]), config), deals)[0]
        for suit in suits
    )

    standing = _standing(view)
    still_to_bid = [(proposal["seat"] + step) % 4 for step in range(4 - len(view["bids"]))]
    imagined = [_Imagined(deal, seat, (), suits, config) for deal in deals]
    declined = _outcomes(imagined, standing, still_to_bid, seat)

    marks = proposal["marks"]
    accepted = Counter({marks: made, -marks: samples - made})
    needed = _marks_needed(view, config, seat)
    accept = _chance(accepted, *needed) > _chance(declined, *needed)
    answer: dict[str, Any] = next(m for m in view["legal_moves"] if m["accept"] == accept)
    return answer


def _chance(outcomes: Mapping[int, float], ours: int, theirs: int) -> float:
    """The chance of winning the game when the hand comes out as ``outcomes``: how many deals end
    with our side that many marks better off, or the other side if negative."""
    # In a fixed order, so that equal outcomes give exactly equal chances and ties stay ties.
    total = 0.0
    for marks, deals in sorted(outcomes.items()):
        won, lost = max(marks, 0), max(-marks, 0)
        total += deals * _game_chance(ours - won, theirs - lost)
    return total / sum(outcomes.values())


def _marks_needed(view: Mapping[str, Any], config: HouseRules, seat: int) -> tuple[int, int]:
    """How many more marks our side, and the other, need to win the game."""
    marks = (view["marks"]["north_south"], view["marks"]["east_west"])
    return config.marks_to_win - marks[seat % 2], config.marks_to_win - marks[1 - seat % 2]


@lru_cache(maxsize=1024)
def _game_chance(ours: int, theirs: int) -> float:
    """The chance of winning the game needing ``ours`` marks against ``theirs``, if every hand from
    here is an even contest for one mark."""
    if ours <= 0:
        return 1.0
    if theirs <= 0:
        return 0.0
    return (_game_chance(ours - 1, theirs) + _game_chance(ours, theirs - 1)) / 2


def _record(
    rules: HandRules, deals: Sequence[Sequence[int]], bid: int | None = None
) -> tuple[int, int]:
    """How many of ``deals`` the declaring side makes its contract on, and the points it takes."""
    made = points = 0
    for deal in deals:
        finished = play_out(Table(rules), deal, PLAYOUTS[rules.contract])
        made += finished.made(bid)
        points += finished.points[rules.declarer % 2]
    return made, points


class _Option(NamedTuple):
    """A bid or pass, and the contract we would play if it won."""

    move: dict[str, Any]
    contract: str | None


def choose_bid(
    view: Mapping[str, Any], config: HouseRules, rng: Random, *, samples: int
) -> dict[str, Any]:
    """The bid, or pass, that leaves our side the best chance of winning the game."""
    options = _worth_considering(view, config)
    if len(options) == 1:
        return options[0].move

    _, knowledge = read_view(view, config)
    seat = knowledge.seat
    suits = _suits(config)
    own_trumps = sorted(
        suits, key=lambda s: estimate(_rules(s, seat, config), knowledge.hand), reverse=True
    )[:_TRUMPS_TRIED]
    standing = _standing(view)
    still_to_bid = [(seat + step) % 4 for step in range(1, 4 - len(view["bids"]))]
    needed = _marks_needed(view, config, seat)

    sampler = DealSampler(knowledge)
    imagined = [
        _Imagined(sampler.sample(rng), seat, own_trumps, suits, config) for _ in range(samples)
    ]

    def after(option: _Option) -> _Standing | None:
        move = option.move
        if _is_pass(move):
            return standing
        return _Standing(seat, move["points"], move["marks"], option.contract)

    def worth(option: _Option) -> float:
        return _chance(_outcomes(imagined, after(option), still_to_bid, seat, own_trumps), *needed)

    def makes(option: _Option) -> int:
        assert option.contract is not None
        return _makes(imagined, option.contract, own_trumps, option.move["points"])

    def is_honest(option: _Option) -> bool:
        """Whether we would make this bid often enough to mean it. A proposal is a question, not a
        claim: our partner looks at its own hand and has the last word."""
        assert option.contract is not None
        if get_contract(option.contract).requires_partner_confirmation():
            return True
        return makes(option) >= _HONEST * samples

    passes = [option for option in options if _is_pass(option.move)]
    bids = [option for option in options if not _is_pass(option.move)]
    # A dealer everyone passed to has no pass to fall back on, honest or not, and then thirty is the
    # least that can go wrong.
    honest = [option for option in bids if is_honest(option)]
    if not passes and not honest:
        honest = [option for option in bids if option.move["points"] is not None]
    # Ties go to a pass, then to the cheapest bid that does as well.
    best = max([*passes, *honest], key=worth)
    if best.move.get("points") is not None:
        for option in honest:
            if (
                option.contract == STANDARD_CONTRACT
                and option.move["marks"] is not None
                and makes(option) >= _CERTAIN * samples
            ):
                return option.move
    return best.move


def _makes(
    imagined: Sequence[_Imagined],
    contract: str,
    own_trumps: Sequence[Suit],
    points: int | None = None,
) -> int:
    """How many deals we make ``contract`` on, naming one trump for all of them if it is ours to
    name. ``points`` of ``None`` is a bid in marks."""
    if contract != STANDARD_CONTRACT:
        return sum(deal.makes_special(contract) for deal in imagined)
    bid = MAX_HAND_POINTS if points is None else points
    return max(sum(deal.own_points(trump) >= bid for deal in imagined) for trump in own_trumps)


def _worth_considering(view: Mapping[str, Any], config: HouseRules) -> list[_Option]:
    """The legal bids less those there is never a reason to make: more marks than it takes to win
    the auction for the same contract, one our partner has already refused this hand, and 42, which
    a mark outranks for the same stake."""
    refused = {bid["contract"] for bid in view["declined_bids"] if bid["seat"] == view["seat"]}
    hand = tuple(parse(tile) for tile in view["hand"])
    unnamed = [
        name
        for name in sorted(config.enabled_contracts)
        if not get_contract(name).requires_partner_confirmation()
    ]
    others: list[_Option] = []
    cheapest: dict[str, _Option] = {}
    for move in view["legal_moves"]:
        if _is_pass(move):
            others.append(_Option(move, None))
        elif move["points"] is not None:
            if move["points"] < MAX_HAND_POINTS:
                others.append(_Option(move, STANDARD_CONTRACT))
        elif move["contract"] is not None:
            if move["contract"] not in refused:
                _keep_cheaper(cheapest, _Option(move, move["contract"]))
        else:
            for name in unnamed:
                if _allows(name, move["marks"], view["seat"], hand, config):
                    _keep_cheaper(cheapest, _Option(move, name))
    return [*others, *cheapest.values()]


def _keep_cheaper(cheapest: dict[str, _Option], option: _Option) -> None:
    assert option.contract is not None
    best = cheapest.setdefault(option.contract, option)
    if option.move["marks"] < best.move["marks"]:
        cheapest[option.contract] = option


def _allows(
    contract: str, marks: int, seat: int, hand: tuple[Domino, ...], config: HouseRules
) -> bool:
    try:
        get_contract(contract).validate_bid(Bid(Seat(seat), marks=marks), hand, config)
    except IllegalMove:
        return False
    return True


def _outcomes(
    imagined: Sequence[_Imagined],
    standing: _Standing | None,
    still_to_bid: Sequence[int],
    seat: int,
    own_trumps: Sequence[Suit] = (),
) -> Counter[int]:
    """How many deals leave ``seat``'s side so many marks better off (negative: worse off), if the
    auction goes on from ``standing``."""
    if standing is not None and standing.marks is not None:
        # Nobody is imagined bidding over marks, so this is already the final bid.
        marks = standing.marks
        if standing.seat == seat and standing.contract is not None:
            made = _makes(imagined, standing.contract, own_trumps)
        else:
            made = round(_BELIEVED * len(imagined))
        sign = 1 if standing.seat % 2 == seat % 2 else -1
        return Counter({sign * marks: made, -sign * marks: len(imagined) - made})

    ours = 0
    kept: list[tuple[_Imagined, int]] = []
    for deal in imagined:
        final = deal.finish_auction(standing, still_to_bid, seat)
        assert final.points is not None
        if final.seat == seat and own_trumps:
            kept.append((deal, final.points))
        else:
            made = deal.points_for(final.seat) >= final.points
            ours += made == (final.seat % 2 == seat % 2)
    if kept:
        # We name one trump for all of these, not knowing which deal it is.
        ours += max(
            sum(deal.own_points(trump) >= bid for deal, bid in kept) for trump in own_trumps
        )
    return Counter({1: ours, -1: len(imagined) - ours})


class _Imagined:
    """One sampled deal, with what each seat would bid and take on it worked out when asked."""

    def __init__(
        self,
        hands: list[int],
        seat: int,
        own_trumps: Sequence[Suit],
        suits: Sequence[Suit],
        config: HouseRules,
    ) -> None:
        self._hands = hands
        self._seat = seat
        self._suits = suits
        self._config = config
        self._own = {
            trump: _declarer_points(_rules(trump, seat, config), hands) for trump in own_trumps
        }
        self._best: dict[int, tuple[float, HandRules]] = {}
        self._points: dict[int, int] = {}
        self._made: dict[str, bool] = {}

    def own_points(self, trump: Suit) -> int:
        return self._own[trump]

    def points_for(self, seat: int) -> int:
        """What another seat takes declaring its best trump."""
        if seat not in self._points:
            self._points[seat] = _declarer_points(self._best_for(seat)[1], self._hands)
        return self._points[seat]

    def makes_special(self, contract: str) -> bool:
        """Whether we would make a contract that is bid in marks, our partner naming the trump it
        likes best if there is one to name."""
        if contract not in self._made:
            trump = None
            if get_contract(contract).requires_declaration():
                partner = (self._seat + 2) % 4
                trump = max(
                    self._suits,
                    key=lambda suit: estimate(
                        _rules(suit, partner, self._config), self._hands[partner]
                    ),
                )
            rules = hand_rules(contract, trump, Seat(self._seat), self._config)
            finished = play_out(Table(rules), self._hands, PLAYOUTS[contract])
            self._made[contract] = finished.made(None)
        return self._made[contract]

    def finish_auction(
        self, standing: _Standing | None, still_to_bid: Sequence[int], us: int
    ) -> _Standing:
        """Everyone left bids as little as they can while they think they can make it, and leaves a
        partner's bid alone."""
        for seat in still_to_bid:
            if standing is not None and standing.seat % 2 == seat % 2:
                continue
            needed = MINIMUM_BID if standing is None else (standing.points or 0) + 1
            if self._best_for(seat)[0] >= needed:
                standing = _Standing(seat, needed)
        if standing is None:
            # Everyone passed, so the dealer has to bid: the last to act, or us if nobody is left.
            standing = _Standing(still_to_bid[-1] if still_to_bid else us, MINIMUM_BID)
        return standing

    def _best_for(self, seat: int) -> tuple[float, HandRules]:
        if seat not in self._best:
            hand = self._hands[seat]
            options = [_rules(suit, seat, self._config) for suit in self._suits]
            self._best[seat] = max(
                ((estimate(rules, hand), rules) for rules in options), key=lambda pair: pair[0]
            )
        return self._best[seat]


def _declarer_points(rules: HandRules, hands: Sequence[int]) -> int:
    return play_out(Table(rules), hands, PLAYOUTS[rules.contract]).points[rules.declarer % 2]


def _rules(trump: Suit, declarer: int, config: HouseRules) -> HandRules:
    return hand_rules(STANDARD_CONTRACT, trump, Seat(declarer), config)


def _suits(config: HouseRules) -> tuple[Suit, ...]:
    return (*NUMBER_SUITS, Suit.DOUBLES) if config.doubles_are_own_suit else NUMBER_SUITS


def _is_pass(move: Mapping[str, Any]) -> bool:
    return bool(move["kind"] == "PASS")
