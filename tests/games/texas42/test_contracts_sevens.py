from __future__ import annotations

from random import Random

import pytest

from tricksy.games.texas42.contracts import get
from tricksy.games.texas42.dominoes import Domino, parse
from tricksy.games.texas42.errors import IllegalMove
from tricksy.games.texas42.game import apply_move, new_game
from tricksy.games.texas42.house_rules import HouseRules
from tricksy.games.texas42.moves import DeclareContract, Pass, PlaceBid, PlayDomino
from tricksy.games.texas42.projection import project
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

from ._helpers import PLAYERS, deal, player_of

SEVENS = get("sevens")


def _trick(winner: Seat, *dominoes: Domino) -> Trick:
    return Trick(plays=tuple(PlayedDomino(seat=winner, domino=d) for d in dominoes), winner=winner)


def _state_with_tricks(tricks: tuple[Trick, ...]) -> GameState:
    hand = HandState(
        dealer=Seat.WEST,
        hands=deal(1),
        bids=(Bid(bidder=Seat.NORTH, contract="sevens", marks=1),),
        declarer=Seat.NORTH,
        contract="sevens",
        trump=None,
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


def test_no_trump_and_all_four_seats_play() -> None:
    assert not SEVENS.requires_declaration()
    assert not SEVENS.requires_partner_confirmation()
    assert SEVENS.sits_out(_state_with_tricks(())) is None


def test_closest_to_seven_wins_and_earliest_play_wins_ties() -> None:
    trick = Trick(
        plays=(
            PlayedDomino(seat=Seat.NORTH, domino=Domino(3, 2)),  # sum 5, distance 2
            PlayedDomino(seat=Seat.EAST, domino=Domino(6, 1)),  # sum 7, distance 0 - takes lead
            PlayedDomino(seat=Seat.SOUTH, domino=Domino(5, 2)),  # sum 7, distance 0 - ties, no beat
            PlayedDomino(seat=Seat.WEST, domino=Domino(4, 0)),  # sum 4, distance 3
        )
    )
    assert SEVENS.trick_winner(trick, None, HouseRules()) is Seat.EAST


def test_sweeping_every_trick_makes_the_bid() -> None:
    tricks = tuple(_trick(Seat.SOUTH, Domino(6, pips)) for pips in range(7))
    assert SEVENS.score_hand(_state_with_tricks(tricks[:6])) is None
    assert SEVENS.score_hand(_state_with_tricks(tricks)) == {Team.NORTH_SOUTH: 1}


def test_losing_a_single_trick_sets_the_bid() -> None:
    tricks = (_trick(Seat.NORTH, Domino(6, 1)), _trick(Seat.EAST, Domino(5, 2)))
    state = _state_with_tricks(tricks)
    assert SEVENS.score_hand(state) == {Team.EAST_WEST: 1}


def _dealt(seed: int) -> GameState:
    """A real game in which East has bid a mark, everybody else passed, and East named sevens. Its
    rules let any leader declare a suit, which sevens has no use for."""
    rng = Random(seed)
    rules = HouseRules(marks_to_win=99, allow_declared_lead="always")
    state = new_game("g", PLAYERS, rules, rng=rng)
    east = player_of(Seat.EAST)
    state = apply_move(state, PlaceBid(east, contract=None, points=None, marks=1), rng=rng)
    for seat in (Seat.SOUTH, Seat.WEST, Seat.NORTH):
        state = apply_move(state, Pass(player_of(seat)), rng=rng)
    return apply_move(state, DeclareContract(east, contract="sevens", trump=None), rng=rng)


def test_everybody_must_play_their_closest_tile_to_seven_whatever_was_led() -> None:
    """The Lechner Hall rule (DESIGN.md §12), through whole hands as each player is shown them."""
    rng = Random(0)
    followed = 0
    for seed in range(40):
        state = _dealt(seed)
        while state.last_hand is None:
            assert state.hand is not None and state.to_act is not None
            player = player_of(state.to_act)
            held = state.hand.hands[state.to_act]
            nearest = min(abs(tile.pips - 7) for tile in held)
            offered = project(state, player)["legal_moves"]
            assert {parse(move["domino"]) for move in offered} == {
                tile for tile in held if abs(tile.pips - 7) == nearest
            }
            assert all(move["declared_suit"] is None for move in offered)
            followed += bool(state.hand.current_trick.plays)
            chosen = parse(rng.choice(offered)["domino"])
            state = apply_move(state, PlayDomino(player, chosen), rng=rng)
    assert followed > 100


def test_another_tile_is_refused_with_the_ones_that_may_be_played() -> None:
    state = _dealt(0)
    assert state.hand is not None
    held = sorted(state.hand.hands[Seat.EAST], key=lambda tile: abs(tile.pips - 7))
    with pytest.raises(IllegalMove, match=f"may not be played now.*{held[0]}"):
        apply_move(state, PlayDomino(player_of(Seat.EAST), held[-1]), rng=Random(0))
