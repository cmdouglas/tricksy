"""One hand's rules, precomputed (DESIGN.md §13.3).

Nothing here restates how a contract plays. :func:`hand_rules` asks the engine's own
:class:`~tricksy.games.texas42.contracts.Contract` which tiles follow each possible lead and which
tile beats which, and stores the answers as bitmasks. A contract's suits, ranking, doubles handling
and tie-breaking are therefore the engine's by construction, with no branch on its name.

The one exception is :data:`_MADE`. ``Contract.score_hand`` needs a full ``GameState`` with every
trick recorded, which is what the simulator exists to avoid building, so the condition for making
each contract is written out again. ``tests/bots/test_simulator.py`` holds both halves to the
engine.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, fields, replace
from functools import cmp_to_key, lru_cache
from typing import Any, Final

from tricksy.games.texas42.contracts import Contract
from tricksy.games.texas42.contracts import get as get_contract
from tricksy.games.texas42.dominoes import FULL_SET, Domino
from tricksy.games.texas42.house_rules import HouseRules
from tricksy.games.texas42.scoring import MAX_HAND_POINTS, TRICKS_PER_HAND
from tricksy.games.texas42.state import GameState, HandState, PlayedDomino, Seat, Trick
from tricksy.games.texas42.suits import Suit, Trump, declarable_suits, is_trump
from tricksy.games.texas42.tricks import declared_lead_permitted

from .tiles import TILE_COUNT, index_of, mask_of, tiles_in

#: A play is a tile index, plus this when it leads the tile as its low end (DESIGN.md §5.2). A tile
#: never has more than one suit besides its default, so one offset covers every declaration.
DECLARED: Final = TILE_COUNT


@dataclass(frozen=True, slots=True)
class Lead:
    """What one opening play means for the rest of its trick."""

    #: Every other tile, in the groups they must be played in: a seat plays from the first group
    #: that it holds any of. Those that follow suit and then the rest, or for sevens by distance.
    order: tuple[int, ...]
    #: For each tile, the tiles that would take the trick from it if played later.
    beaten_by: tuple[int, ...]
    #: The first group of ``order``, which is asked for the most.
    follow: int


@dataclass(frozen=True, slots=True)
class HandRules:
    contract: str
    declarer: Seat
    opening_leader: Seat
    #: Who plays after each seat, skipping one that sits out.
    next_seat: tuple[int, ...]
    #: Plays that complete a trick: four, or three when a seat sits out.
    trick_size: int
    trumps: int
    #: Every possible opening play, declared leads included, whether or not the house allows them.
    leads: Mapping[int, Lead]
    #: Every tile, in the groups they must be led in, as in :attr:`Lead.order`.
    lead_order: tuple[int, ...]
    #: Tiles that may be led as their low end on the first trick, and on later ones.
    declarable_first: int
    declarable_later: int

    def made(self, points: int, tricks: int, bid: int | None) -> bool:
        """Whether the declaring side made its contract, given the points and tricks it took.
        ``bid`` is the points bid, or ``None`` for one in marks, and matters only to standard."""
        return _MADE[self.contract](points, tricks, bid)


def _made_points(points: int, tricks: int, bid: int | None) -> bool:
    return points >= (MAX_HAND_POINTS if bid is None else bid)


def _took_nothing(points: int, tricks: int, bid: int | None) -> bool:
    return tricks == 0


def _took_every_trick(points: int, tricks: int, bid: int | None) -> bool:
    return tricks == TRICKS_PER_HAND


def _took_every_point(points: int, tricks: int, bid: int | None) -> bool:
    return points == MAX_HAND_POINTS


_MADE: Final[Mapping[str, Callable[[int, int, int | None], bool]]] = {
    "standard": _made_points,
    "nello": _took_nothing,
    "nello_low": _took_nothing,
    "sevens": _took_every_trick,
    "plunge": _took_every_point,
    "splash": _took_every_point,
}


class _ByValue:
    """A ``HouseRules`` that can key a cache. The real one holds a dict, so it is not hashable; this
    compares every field it has, including any added later."""

    __slots__ = ("config", "key")

    def __init__(self, config: HouseRules) -> None:
        self.config = config
        self.key = tuple(_hashable(getattr(config, field.name)) for field in fields(config))

    def __hash__(self) -> int:
        return hash(self.key)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, _ByValue) and self.key == other.key


def _hashable(value: Any) -> Any:
    if isinstance(value, Mapping):
        return tuple(sorted((key, _hashable(item)) for key, item in value.items()))
    return value


def hand_rules(contract_name: str, trump: Trump, declarer: Seat, config: HouseRules) -> HandRules:
    """Work out how a hand of ``contract_name`` plays. That takes milliseconds, and a bot asks again
    at every turn of the same hand, so recent answers are kept."""
    return _hand_rules(contract_name, trump, declarer, _ByValue(config))


@lru_cache(maxsize=64)
def _hand_rules(contract_name: str, trump: Trump, declarer: Seat, by_value: _ByValue) -> HandRules:
    config = by_value.config
    contract = get_contract(contract_name)
    # The engine's questions take a GameState. This one holds only what is public: no hands.
    hand = HandState(
        dealer=Seat.NORTH, declarer=declarer, contract=contract_name, trump=trump, hands={}
    )
    state = GameState(game_id="", config=config, players={}, hand=hand)
    after_a_trick = replace(hand, completed_tricks=(Trick(),))

    sitting_out = contract.sits_out(state)
    active = [seat for seat in Seat if seat != sitting_out]
    next_seat = tuple(
        next(s for step in range(1, 5) if (s := Seat((seat + step) % 4)) in active) for seat in Seat
    )

    leads = _leads(contract_name, trump, by_value)
    two_way = mask_of(FULL_SET[play - DECLARED] for play in leads if play >= DECLARED)

    return HandRules(
        contract=contract_name,
        declarer=declarer,
        opening_leader=contract.opening_leader(state),
        next_seat=next_seat,
        trick_size=len(active),
        trumps=mask_of(domino for domino in FULL_SET if is_trump(domino, trump, config)),
        leads=leads,
        lead_order=_order(contract, FULL_SET, Trick(), trump, config),
        declarable_first=two_way if declared_lead_permitted(config, hand) else 0,
        declarable_later=two_way if declared_lead_permitted(config, after_a_trick) else 0,
    )


@lru_cache(maxsize=64)
def _leads(contract_name: str, trump: Trump, by_value: _ByValue) -> Mapping[int, Lead]:
    """The slow part of :func:`hand_rules`, kept separately because it does not depend on who
    declares: weighing up an auction asks about every seat."""
    contract, config = get_contract(contract_name), by_value.config
    leads: dict[int, Lead] = {}
    for domino in FULL_SET:
        tile = index_of(domino)
        leads[tile] = _lead(contract, domino, None, trump, config)
        for suit in declarable_suits(domino, trump, config):
            leads[tile + DECLARED] = _lead(contract, domino, suit, trump, config)
    return leads


def _lead(
    contract: Contract, led: Domino, declared: Suit | None, trump: Trump, config: HouseRules
) -> Lead:
    opening = PlayedDomino(seat=Seat.NORTH, domino=led)
    others = tuple(domino for domino in FULL_SET if domino != led)
    order = _order(contract, others, Trick(plays=(opening,), declared_suit=declared), trump, config)

    def takes_it(*later: Domino) -> bool:
        """Whether the last of ``later`` wins, all of them having been played in that order."""
        plays = (opening, *(PlayedDomino(Seat(i), d) for i, d in enumerate(later, start=1)))
        winner = contract.trick_winner(Trick(plays=plays, declared_suit=declared), trump, config)
        return winner == len(later)

    def compare(a: Domino, b: Domino) -> int:
        return int(takes_it(b, a)) - int(takes_it(a, b))

    # Sort the tiles that beat the lead, strongest first, then walk down: what beats a tile is
    # everything already passed, except those it ties with. Sorting needs far fewer questions than
    # comparing every pair.
    contenders = sorted((d for d in others if takes_it(d)), key=cmp_to_key(compare), reverse=True)
    beaten_by = [mask_of(contenders)] * TILE_COUNT
    passed = stronger = 0
    for previous, domino in zip([None, *contenders], contenders, strict=False):
        if previous is not None and compare(previous, domino) != 0:
            stronger = passed
        beaten_by[index_of(domino)] = stronger
        passed |= 1 << index_of(domino)
    return Lead(order=order, beaten_by=tuple(beaten_by), follow=order[0])


def _order(
    contract: Contract, tiles: tuple[Domino, ...], trick: Trick, trump: Trump, config: HouseRules
) -> tuple[int, ...]:
    """The groups in which ``tiles`` must be played to ``trick``. A contract offered every tile at
    once hands back those that come first; offered what is left, those that come next."""
    groups = []
    while tiles:
        first = contract.legal_plays(tiles, trick, trump, config)
        groups.append(mask_of(first))
        tiles = tuple(domino for domino in tiles if domino not in first)
    return tuple(groups)


def first_held(hand: int, order: tuple[int, ...]) -> int:
    """The tiles in ``hand`` that may be played, given the ``order`` they must be played in."""
    for group in order:
        if held := hand & group:
            return held
    return 0


def opening_plays(hand: int, declarable: int) -> list[int]:
    """Every way to lead from ``hand``, given which tiles may be declared."""
    return tiles_in(hand) + [tile + DECLARED for tile in tiles_in(hand & declarable)]
