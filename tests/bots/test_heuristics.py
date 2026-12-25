"""The playout heuristics, one habit at a time. North declares, and in the standard hands fours are
trump."""

from __future__ import annotations

import pytest

from tricksy.bots.heuristics import PLAYOUTS, standard
from tricksy.bots.rules import hand_rules
from tricksy.bots.simulator import Table
from tricksy.bots.tiles import index_of, mask_of
from tricksy.games.texas42.contracts import available
from tricksy.games.texas42.dominoes import FULL_SET, parse
from tricksy.games.texas42.house_rules import HouseRules
from tricksy.games.texas42.state import Seat
from tricksy.games.texas42.suits import Suit


def _mask(tiles: str) -> int:
    return mask_of(parse(tile) for tile in tiles.split())


_ALL_TRUMPS = "4-0 4-1 4-2 4-3 4-4 5-4 6-4"

#: habit: (hand, the trick so far, who led it, tiles gone earlier, the right play)
_HABITS = {
    "the declarer draws trump from the top": ("4-4 4-3 6-6 2-1", "", Seat.NORTH, "", "4-4"),
    "a defender does not": ("4-4 4-3 6-6 2-1", "", Seat.EAST, "", "6-6"),
    "cash the winner worth most": ("5-5 6-6 2-1", "", Seat.EAST, "", "5-5"),
    "with no winner, lead nothing of value": ("5-0 3-2 2-1", "", Seat.EAST, "", "2-1"),
    "last in, give a winning partner count": ("5-0 5-1", "5-3 5-5 5-2", Seat.NORTH, "", "5-0"),
    "give a winning opponent none": ("5-0 5-1", "5-5 5-3 5-2", Seat.NORTH, "", "5-1"),
    "last in, win with count": ("6-4 4-3", "6-6 6-5 6-2", Seat.NORTH, "", "6-4"),
    "give a partner who can be trumped none": ("5-0 5-1", "5-5 5-2", Seat.NORTH, "", "5-1"),
    "give an unbeatable partner count": ("5-0 5-1", "5-5 5-2", Seat.NORTH, _ALL_TRUMPS, "5-0"),
    "make a forced play": ("5-1 6-6 4-4", "5-5", Seat.NORTH, "", "5-1"),
}


@pytest.mark.parametrize(
    ("hand", "trick", "leader", "gone", "expected"), _HABITS.values(), ids=_HABITS
)
def test_habit(hand: str, trick: str, leader: Seat, gone: str, expected: str) -> None:
    table = Table(hand_rules("standard", Suit.FOURS, Seat.NORTH, HouseRules()))
    table.to_act = leader
    table.played = _mask(gone)
    for tile in trick.split():
        table.play(index_of(parse(tile)))
    assert str(FULL_SET[standard(table, _mask(hand))]) == expected


def test_every_contract_has_a_playout() -> None:
    assert set(PLAYOUTS) == set(available())


#: habit: (contract, hand, the trick so far, who led it, the right play). South sits out nello.
_SPECIAL_HABITS = {
    "nello: lead what is most easily beaten": ("nello", "6-5 3-1 1-0", "", Seat.NORTH, "1-0"),
    "nello: go under with the highest that fits": ("nello", "6-2 6-4 1-0", "6-5", Seat.WEST, "6-4"),
    "nello: throw off the most dangerous tile": ("nello", "6-5 1-0", "3-2", Seat.WEST, "6-5"),
    "nello: a defender leaves the declarer winning": (
        "nello",
        "5-4 5-1",
        "5-3 5-2",
        Seat.NORTH,
        "5-1",
    ),
    "sevens: lead the surest tile": ("sevens", "6-6 5-2 1-0", "", Seat.NORTH, "5-2"),
    "sevens: take the trick as surely as possible": ("sevens", "6-4 6-1", "6-5", Seat.EAST, "6-1"),
    "sevens: leave a safe partner alone": ("sevens", "6-2 6-6", "6-1", Seat.NORTH, "6-6"),
}


@pytest.mark.parametrize(
    ("contract", "hand", "trick", "leader", "expected"),
    _SPECIAL_HABITS.values(),
    ids=_SPECIAL_HABITS,
)
def test_special_habit(contract: str, hand: str, trick: str, leader: Seat, expected: str) -> None:
    table = Table(hand_rules(contract, None, Seat.NORTH, HouseRules()))
    table.to_act = leader
    for tile in trick.split():
        table.play(index_of(parse(tile)))
    assert str(FULL_SET[PLAYOUTS[contract](table, _mask(hand))]) == expected
