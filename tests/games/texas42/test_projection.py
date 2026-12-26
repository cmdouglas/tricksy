"""Phase 1.5 (ROADMAP.md): project() is the only gate for hidden information (invariant 5), so
this suite's centerpiece is the leakage test - walking the projected structure of real, played
games and asserting no tile held by another seat ever appears in it.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from random import Random
from typing import Any

import pytest

from tricksy.games.texas42.contracts import available
from tricksy.games.texas42.dominoes import parse
from tricksy.games.texas42.game import apply_move, legal_moves, new_game
from tricksy.games.texas42.house_rules import HouseRules
from tricksy.games.texas42.moves import (
    ConfirmBid,
    DeclareContract,
    Move,
    Pass,
    PlaceBid,
    PlayDomino,
)
from tricksy.games.texas42.projection import project
from tricksy.games.texas42.state import GameState, Phase, Seat

from ._helpers import (
    PLAYERS,
    custom_deal,
    drive_to_game_over,
    first_option,
    make_game,
    player_of,
    prefer_contract,
)

CONFIG = HouseRules(
    enabled_contracts=frozenset({"standard", "nello", "plunge", "sevens"}), marks_to_win=1
)


def _walk_strings(value: Any) -> Iterator[str]:
    """Every leaf string in a nested dict/list structure - the shape project() returns."""
    if isinstance(value, dict):
        for item in value.values():
            yield from _walk_strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _walk_strings(item)
    elif isinstance(value, str):
        yield value


def _hidden_tiles(state: GameState, seat: Seat) -> set[str]:
    hand = state.hand
    assert hand is not None
    return {
        str(domino)
        for other_seat, tiles in hand.hands.items()
        if other_seat != seat
        for domino in tiles
    }


def _snapshots(contract_name: str, seed: int) -> list[GameState]:
    rng = Random(seed)
    state = new_game(f"g-{contract_name}", PLAYERS, CONFIG, rng=rng)
    snapshots: list[GameState] = [state]
    drive_to_game_over(
        state, prefer_contract(contract_name), rng, on_state=snapshots.append, max_moves=200
    )
    return snapshots


def _drive_until_playing(state: GameState, contract_name: str, rng: Random) -> GameState:
    choose = prefer_contract(contract_name)
    for _ in range(200):
        if state.phase is Phase.PLAYING:
            return state
        seat = state.to_act
        assert seat is not None
        move = choose(state, legal_moves(state, player_of(seat)))
        state = apply_move(state, move, rng=rng)
    raise AssertionError(f"never reached PLAYING while bidding for {contract_name}")


@pytest.mark.parametrize("contract_name", ["standard", "nello"])
def test_no_foreign_tile_ever_appears_in_a_projection(contract_name: str) -> None:
    for state in _snapshots(contract_name, seed=1):
        if state.hand is None:
            continue
        for seat in Seat:
            hidden = _hidden_tiles(state, seat)
            projected = project(state, player_of(seat))
            # The last hand used the same 28 tiles, so it is checked on its own below.
            del projected["last_hand"]
            leaked = hidden & set(_walk_strings(projected))
            assert not leaked, f"{contract_name}, seat {seat}: leaked {leaked}"


@pytest.mark.parametrize("contract_name", ["standard", "nello", "sevens"])
def test_the_last_hand_shows_what_was_played_and_nothing_else(contract_name: str) -> None:
    rng = Random(1)
    config = replace(CONFIG, marks_to_win=7)
    finished = 0

    def check(before: GameState, move: Move, after: GameState) -> None:
        nonlocal finished
        assert after.hand is not before.hand or after.last_hand is before.last_hand
        if after.last_hand is before.last_hand:
            return
        finished += 1
        assert before.hand is not None and isinstance(move, PlayDomino)
        tricks = (*before.hand.completed_tricks, before.hand.current_trick)
        played = {str(play.domino) for trick in tricks for play in trick.plays} | {str(move.domino)}
        for seat in Seat:
            shown = project(after, player_of(seat))["last_hand"]
            assert set(_walk_strings(shown)) - {before.hand.contract} == played
            assert shown["contract"] == before.hand.contract
            assert shown["declarer"] == before.hand.declarer
            assert len(shown["completed_tricks"]) == len(before.hand.completed_tricks) + 1
            gained = {
                side: total - project(before, player_of(seat))["marks"][side]
                for side, total in project(after, player_of(seat))["marks"].items()
            }
            assert shown["marks_won"] == gained

    drive_to_game_over(
        new_game("g-last", PLAYERS, config, rng=rng),
        prefer_contract(contract_name),
        rng,
        on_transition=check,
        max_moves=1000,
    )
    assert finished >= 2, "both a hand that dealt another and the one that ended the game"


def test_there_is_no_last_hand_during_the_first() -> None:
    state = new_game("g-first", PLAYERS, CONFIG, rng=Random(1))
    assert project(state, player_of(Seat.NORTH))["last_hand"] is None


def test_own_hand_matches_state() -> None:
    rng = Random(2)
    state = new_game("g-own-hand", PLAYERS, CONFIG, rng=rng)
    assert state.hand is not None
    for seat in Seat:
        projected = project(state, player_of(seat))
        assert projected["hand"] == [str(domino) for domino in state.hand.hands[seat]]


def test_hand_notation_is_parseable() -> None:
    rng = Random(8)
    state = new_game("g-notation", PLAYERS, CONFIG, rng=rng)
    assert state.hand is not None
    projected = project(state, player_of(Seat.NORTH))
    parsed = {parse(text) for text in projected["hand"]}
    assert parsed == set(state.hand.hands[Seat.NORTH])


def test_legal_moves_empty_unless_it_is_the_callers_turn() -> None:
    rng = Random(3)
    state = new_game("g-legal-moves", PLAYERS, CONFIG, rng=rng)
    assert state.to_act is not None
    for seat in Seat:
        projected = project(state, player_of(seat))
        if seat == state.to_act:
            assert projected["legal_moves"], "the seat to act should see at least one legal move"
        else:
            assert projected["legal_moves"] == []


def test_legal_moves_match_the_engines_own_enumeration() -> None:
    rng = Random(4)
    state = new_game("g-legal-moves-match", PLAYERS, CONFIG, rng=rng)
    assert state.to_act is not None
    actor = player_of(state.to_act)
    projected = project(state, actor)

    expected_kinds = [move.kind for move in legal_moves(state, actor)]
    assert [move["kind"] for move in projected["legal_moves"]] == expected_kinds


def test_nello_hand_shows_contract_and_declarer_with_no_trump() -> None:
    rng = Random(5)
    state = new_game("g-nello", PLAYERS, CONFIG, rng=rng)
    state = _drive_until_playing(state, "nello", rng)
    assert state.hand is not None and state.hand.declarer is not None

    projected = project(state, player_of(state.hand.declarer))
    assert projected["contract"] == "nello"
    assert projected["declarer"] == state.hand.declarer.value
    assert projected["trump"] is None


def test_game_over_projection_has_no_active_hand_fields() -> None:
    rng = Random(6)
    state = new_game("g-over", PLAYERS, HouseRules(marks_to_win=1), rng=rng)
    final = drive_to_game_over(state, first_option, rng)
    assert final.phase is Phase.GAME_OVER

    for seat in Seat:
        projected = project(final, player_of(seat))
        assert projected["phase"] == "GAME_OVER"
        assert projected["hand"] is None
        assert projected["dealer"] is None
        assert projected["declarer"] is None
        assert projected["contract"] is None
        assert projected["trump"] is None
        assert projected["bids"] == []
        assert projected["high_bid"] is None
        assert projected["pending_bid"] is None
        assert projected["current_trick"] is None
        assert projected["completed_tricks"] == []
        assert projected["to_act"] is None
        assert projected["legal_moves"] == []
        assert sum(projected["marks"].values()) == sum(final.marks.values())


def _bid_view(seat: Seat, **overrides: Any) -> dict[str, Any]:
    return {"seat": seat.value, "contract": None, "points": None, "marks": None, **overrides}


def _assert_auction(
    state: GameState,
    *,
    bids: list[dict[str, Any]],
    high_bid: dict[str, Any] | None,
    pending_bid: dict[str, Any] | None = None,
    declined_bids: tuple[dict[str, Any], ...] = (),
) -> None:
    """The auction is public, so every seat must see exactly the same one."""
    for seat in Seat:
        projected = project(state, player_of(seat))
        assert projected["bids"] == bids
        assert projected["high_bid"] == high_bid
        assert projected["pending_bid"] == pending_bid
        assert projected["declined_bids"] == list(declined_bids)


def test_every_seat_sees_the_auction_as_it_unfolds_and_through_play() -> None:
    rng = Random(9)
    state = new_game("g-auction", PLAYERS, CONFIG, rng=rng)
    _assert_auction(state, bids=[], high_bid=None)

    def act(move: Move) -> None:
        nonlocal state
        state = apply_move(state, move, rng=rng)

    act(PlaceBid(actor=player_of(Seat.EAST), contract=None, points=41, marks=None))
    east = _bid_view(Seat.EAST, points=41)
    _assert_auction(state, bids=[east], high_bid=east)

    act(Pass(actor=player_of(Seat.SOUTH)))
    bids = [east, _bid_view(Seat.SOUTH)]
    _assert_auction(state, bids=bids, high_bid=east)

    # Any mark bid outranks any points bid, which is why ``high_bid`` is the engine's answer.
    act(PlaceBid(actor=player_of(Seat.WEST), marks=1))
    west = _bid_view(Seat.WEST, marks=1)
    _assert_auction(state, bids=[*bids, west], high_bid=west)

    act(Pass(actor=player_of(Seat.NORTH)))
    assert state.phase is Phase.DECLARING
    bids = [*bids, west, _bid_view(Seat.NORTH)]
    _assert_auction(state, bids=bids, high_bid=west)
    assert project(state, player_of(Seat.NORTH))["contract"] is None

    act(DeclareContract(actor=player_of(Seat.WEST), contract="nello"))
    _assert_auction(state, bids=bids, high_bid=west)
    assert project(state, player_of(Seat.NORTH))["contract"] == "nello"


def test_nobody_else_can_tell_what_a_mark_bid_is_for() -> None:
    """West holds a hand made for nello, then one made for trumps. After the same bid the others see
    the same thing, right up to West's own choice."""
    config = HouseRules(enabled_contracts=frozenset(available()))
    low = tuple(parse(t) for t in ["0-0", "1-0", "2-0", "2-1", "3-0", "3-1", "3-2"])
    fours = tuple(parse(t) for t in ["4-4", "6-4", "5-4", "4-3", "4-2", "4-1", "6-6"])
    seen = []
    for hand in (low, fours):
        state = make_game(custom_deal(west=hand), config=config, dealer=Seat.SOUTH)
        state = apply_move(state, PlaceBid(actor=player_of(Seat.WEST), marks=2), rng=Random(0))
        views = []
        for seat in (Seat.NORTH, Seat.EAST, Seat.SOUTH, None):
            if seat is not None:
                view = project(state, player_of(seat))
                views.append({k: v for k, v in view.items() if k not in ("hand", "legal_moves")})
                state = apply_move(state, Pass(actor=player_of(seat)), rng=Random(0))
        assert state.phase is Phase.DECLARING
        view = project(state, player_of(Seat.NORTH))
        assert view["legal_moves"] == []
        views.append({k: v for k, v in view.items() if k != "hand"})
        seen.append(views)
    assert seen[0] == seen[1]


@pytest.mark.parametrize("accept", [True, False])
def test_a_plunge_is_visible_while_pending_and_after_either_answer(
    accept: bool,
) -> None:
    config = HouseRules(contract_options={"plunge": {"minimum_doubles": 0}})
    rng = Random(10)
    state = new_game("g-plunge", PLAYERS, config, rng=rng)
    state = apply_move(
        state,
        PlaceBid(actor=player_of(Seat.EAST), contract="plunge", points=None, marks=4),
        rng=rng,
    )
    proposal = {"seat": Seat.EAST.value, "contract": "plunge", "marks": 4}
    _assert_auction(state, bids=[], high_bid=None, pending_bid=proposal)

    state = apply_move(state, ConfirmBid(actor=player_of(Seat.WEST), accept=accept), rng=rng)
    plunge = _bid_view(Seat.EAST, contract="plunge", marks=4)
    if accept:
        _assert_auction(state, bids=[plunge], high_bid=plunge)
    else:
        _assert_auction(state, bids=[], high_bid=None, declined_bids=(proposal,))


def test_unseated_player_raises_key_error() -> None:
    rng = Random(7)
    state = new_game("g-unseated", PLAYERS, CONFIG, rng=rng)
    with pytest.raises(KeyError):
        project(state, "not-a-player")


@pytest.mark.parametrize("contract_name", ["standard", "plunge", "nello", "sevens"])
def test_points_taken_and_needed_say_who_has_won_the_hand(contract_name: str) -> None:
    """The last trick, and no earlier one, takes one side to what it needs."""
    rng = Random(3)
    rules = HouseRules(contract_options={"plunge": {"minimum_doubles": 0}}, marks_to_win=9)
    finished = 0

    def check(before: GameState, move: Move, after: GameState) -> None:
        nonlocal finished
        view = project(after, PLAYERS[Seat.NORTH])
        if view["contract"] is None:
            assert view["points_needed"] is None
        elif view["phase"] == "PLAYING":
            assert (view["points_needed"] is None) == (contract_name in ("nello", "sevens"))
            assert not _sides_there(view)
        if after.last_hand is before.last_hand or view["last_hand"]["points_needed"] is None:
            return
        finished += 1
        assert _sides_there(view["last_hand"]) == [
            side for side, marks in view["last_hand"]["marks_won"].items() if marks
        ]

    drive_to_game_over(
        new_game("g-points", PLAYERS, rules, rng=rng),
        prefer_contract(contract_name),
        rng,
        on_transition=check,
        max_moves=2000,
    )
    assert finished or contract_name in ("nello", "sevens")


def _sides_there(hand: dict[str, Any]) -> list[str]:
    if hand["points_needed"] is None:
        return []
    taken = {"north_south": 0, "east_west": 0}
    for trick in hand["completed_tricks"]:
        taken["east_west" if trick["winner"] % 2 else "north_south"] += trick["points"]
    return [side for side, needed in hand["points_needed"].items() if taken[side] >= needed]
