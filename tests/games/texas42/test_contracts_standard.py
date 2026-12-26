from __future__ import annotations

from dataclasses import replace

import pytest

from tricksy.games.texas42.contracts import get
from tricksy.games.texas42.dominoes import Domino
from tricksy.games.texas42.house_rules import HouseRules
from tricksy.games.texas42.scoring import needed_to_set
from tricksy.games.texas42.state import (
    Bid,
    GameState,
    HandState,
    Phase,
    PlayedDomino,
    Seat,
    Team,
    Trick,
)
from tricksy.games.texas42.suits import Suit

from ._helpers import PLAYERS, deal

STANDARD = get("standard")


def _trick(winner: Seat, *dominoes: Domino) -> Trick:
    return Trick(plays=tuple(PlayedDomino(seat=winner, domino=d) for d in dominoes), winner=winner)


def _state_with_tricks(bid_points: int, tricks: tuple[Trick, ...]) -> GameState:
    hand = HandState(
        dealer=Seat.WEST,
        hands=deal(1),
        bids=(Bid(bidder=Seat.NORTH, points=bid_points),),
        declarer=Seat.NORTH,
        contract="standard",
        trump=Suit.SIXES,
        completed_tricks=tricks,
    )
    return GameState(
        game_id="g",
        config=HouseRules(),
        players=dict(PLAYERS),
        phase=Phase.HAND_COMPLETE,
        marks={Team.NORTH_SOUTH: 0, Team.EAST_WEST: 0},
        hand=hand,
    )


@pytest.mark.parametrize("took_all", [True, False])
def test_a_bid_in_marks_needs_every_point_and_is_worth_what_was_bid(took_all: bool) -> None:
    last = Seat.NORTH if took_all else Seat.EAST
    tricks = (
        _trick(Seat.NORTH, Domino(5, 5), Domino(6, 4)),
        _trick(Seat.NORTH, Domino(5, 0), Domino(4, 1), Domino(3, 2)),
        *(_trick(Seat.NORTH, Domino(6, 6)) for _ in range(4)),
        _trick(last, Domino(1, 1)),
    )
    state = _state_with_tricks(30, tricks)
    assert state.hand is not None
    bid = Bid(bidder=Seat.NORTH, marks=3)
    state = replace(state, hand=replace(state.hand, bids=(bid,)))
    winner = Team.NORTH_SOUTH if took_all else Team.EAST_WEST
    assert STANDARD.score_hand(state) == {winner: 3}


def test_no_confirmation_and_declarer_declares_and_leads() -> None:
    assert not STANDARD.requires_partner_confirmation()
    assert STANDARD.requires_declaration()
    assert STANDARD.sits_out(_state_with_tricks(30, ())) is None


def test_declaring_seat_and_opening_leader_are_the_bidder() -> None:
    state = _state_with_tricks(30, ())
    assert STANDARD.declaring_seat(state) is Seat.NORTH
    assert STANDARD.opening_leader(state) is Seat.NORTH


def test_bid_made_exactly_scores_the_declaring_team_one_mark() -> None:
    tricks = (
        _trick(Seat.NORTH, Domino(6, 4)),  # 10 count + 1 = 11
        _trick(Seat.NORTH, Domino(5, 0)),  # 5 + 1 = 6
        _trick(Seat.NORTH, Domino(4, 1)),  # 5 + 1 = 6
        _trick(Seat.NORTH, Domino(3, 2)),  # 5 + 1 = 6
        _trick(Seat.NORTH, Domino(1, 1)),  # 0 + 1 = 1
        # total: 30 exactly
    )
    state = _state_with_tricks(30, tricks)
    assert STANDARD.score_hand(state) == {Team.NORTH_SOUTH: 1}


def test_bid_set_by_one_scores_the_defending_team_one_mark() -> None:
    tricks = (
        _trick(Seat.NORTH, Domino(6, 4)),
        _trick(Seat.NORTH, Domino(5, 0)),
        _trick(Seat.NORTH, Domino(4, 1)),
        _trick(Seat.NORTH, Domino(3, 2)),
        _trick(Seat.EAST, Domino(5, 5)),
        _trick(Seat.EAST, Domino(1, 1)),
        _trick(Seat.EAST, Domino(2, 2)),
        # total: 29, one short of the 30 bid
    )
    state = _state_with_tricks(30, tricks)
    assert STANDARD.score_hand(state) == {Team.EAST_WEST: 1}


def test_the_two_sides_cannot_both_have_what_they_need() -> None:
    assert STANDARD.points_needed(Bid(bidder=Seat.NORTH, points=30)) == 30
    assert needed_to_set(30) == 13
    assert STANDARD.points_needed(Bid(bidder=Seat.NORTH, marks=2)) == 42
    assert needed_to_set(42) == 1


def test_a_hand_is_scored_as_soon_as_the_bid_is_out_of_reach_and_no_sooner() -> None:
    count = _trick(Seat.EAST, Domino(5, 5))  # 10 + 1: the declarer can still take 31
    assert STANDARD.score_hand(_state_with_tricks(31, (count,))) is None
    assert STANDARD.score_hand(_state_with_tricks(32, (count,))) == {Team.EAST_WEST: 1}


def test_a_bid_in_marks_is_lost_with_the_first_trick() -> None:
    state = _state_with_tricks(30, (_trick(Seat.EAST, Domino(1, 1)),))
    assert state.hand is not None
    bid = Bid(bidder=Seat.NORTH, marks=2)
    state = replace(state, hand=replace(state.hand, bids=(bid,)))
    assert STANDARD.score_hand(state) == {Team.EAST_WEST: 2}
