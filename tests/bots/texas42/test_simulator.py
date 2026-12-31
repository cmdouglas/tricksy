"""The simulator is a second implementation of the rules, and this is what makes that acceptable:
real hands of every contract, under every house rule that changes how tiles play, go through both it
and the engine, and they must agree on every legal play, every trick and every result."""

from __future__ import annotations

from random import Random

import pytest

from tricksy.bots.texas42.rules import _MADE, DECLARED, hand_rules
from tricksy.bots.texas42.simulator import Table, play_out
from tricksy.bots.texas42.tiles import index_of, mask_of
from tricksy.games.texas42.dominoes import FULL_SET
from tricksy.games.texas42.game import apply_move, legal_moves
from tricksy.games.texas42.house_rules import HouseRules
from tricksy.games.texas42.moves import PlayDomino
from tricksy.games.texas42.state import GameState, Seat, Team, team_of
from tricksy.games.texas42.suits import Suit

from ...games.texas42._helpers import player_of
from ._helpers import CONFIGS, CONTRACTS, config_for, hand_ready_to_play


def _start(contract: str, config: HouseRules, rng: Random) -> tuple[GameState, Table, list[int]]:
    state = None
    while state is None:
        state = hand_ready_to_play(contract, config, rng)
    assert state.hand is not None and state.hand.declarer is not None
    table = Table(hand_rules(contract, state.hand.trump, state.hand.declarer, config))
    return state, table, [mask_of(state.hand.hands[seat]) for seat in Seat]


def _engine_plays(state: GameState) -> dict[int, PlayDomino]:
    """The engine's legal moves, keyed the way the simulator writes a play."""
    assert state.to_act is not None
    plays = {}
    for move in legal_moves(state, player_of(state.to_act)):
        assert isinstance(move, PlayDomino)
        offset = DECLARED if move.declared_suit is not None else 0
        plays[index_of(move.domino) + offset] = move
    return plays


def _play_both(state: GameState, table: Table, hands: list[int], line: list[int] | Random) -> bool:
    """Play one hand through engine and simulator together, following ``line`` or at random, and
    check them against each other at every step. Returns whether the declaring side made it.

    The engine stops once the result is settled. The simulator then plays on alone to the last tile,
    which is what shows that the engine was right to stop."""
    assert state.hand is not None and state.hand.declarer is not None
    declaring = team_of(state.hand.declarer)
    bid = next(b.points for b in state.hand.bids if not b.is_pass)
    before = dict(state.marks)
    hands = list(hands)
    turn = 0
    while not table.is_over:
        legal = sorted(table.legal_plays(hands[table.to_act]))
        play = line.choice(legal) if isinstance(line, Random) else line[turn]
        if state.last_hand is None:
            assert table.to_act == state.to_act
            plays = _engine_plays(state)
            assert legal == sorted(plays)
            state = apply_move(state, plays[play], rng=Random(0))
        hands[table.to_act] &= ~(1 << play % DECLARED)
        table.play(play)
        turn += 1

    # The engine has scored the hand and dealt another, so its verdict is in who gained marks.
    gained = {team for team in Team if state.marks[team] > before[team]}
    assert len(gained) == 1
    made = table.made(bid)
    assert made == (gained == {declaring})
    return made


@pytest.mark.parametrize("config", CONFIGS.values(), ids=CONFIGS)
@pytest.mark.parametrize("contract", CONTRACTS)
def test_random_hands_play_identically(contract: str, config: HouseRules) -> None:
    rng = Random(f"{contract}-equivalence")
    for _ in range(12):
        _play_both(*_start(contract, config, rng), rng)


@pytest.mark.parametrize("wanted", [True, False], ids=["made", "set"])
@pytest.mark.parametrize("contract", CONTRACTS)
def test_both_outcomes_of_every_contract_are_scored_identically(
    contract: str, wanted: bool
) -> None:
    """Random play hardly ever makes an all-or-nothing contract, so the test above could agree that
    every such hand was set and prove little. Here the simulator, being fast, searches for a hand
    with the wanted outcome, and the engine is then made to play that exact line."""
    rng = Random(f"{contract}-outcomes")
    line: list[int] = []

    def random_play(now: Table, hand: int) -> int:
        line.append(rng.choice(now.legal_plays(hand)))
        return line[-1]

    # Some deals cannot come out as wanted however they are played, so try many of them.
    for _ in range(200):
        state, table, hands = _start(contract, config_for(), rng)
        assert state.hand is not None
        bid = next(b.points for b in state.hand.bids if not b.is_pass)
        for _ in range(200):
            line.clear()
            if play_out(table, hands, random_play).made(bid) is wanted:
                assert _play_both(state, table, hands, line) is wanted
                return
    raise AssertionError(f"no {contract} hand came out {'made' if wanted else 'set'}")


@pytest.mark.parametrize("contract", [c for c in CONTRACTS if not c.startswith("nello")])
def test_every_point_is_taken_by_somebody(contract: str) -> None:
    rng = Random(5)
    _, table, hands = _start(contract, config_for(), rng)
    final = play_out(table, hands, lambda now, hand: rng.choice(now.legal_plays(hand)))
    assert sum(final.points) == 42
    assert final.played == mask_of(FULL_SET)


def test_playing_out_leaves_the_starting_position_alone() -> None:
    rng = Random(6)
    _, table, hands = _start("standard", config_for(), rng)
    before = list(hands)
    play_out(table, hands, lambda now, hand: now.legal_plays(hand)[0])
    assert hands == before
    assert table.played == 0 and table.points == [0, 0] and table.lead is None


def test_every_registered_contract_can_be_scored() -> None:
    assert set(_MADE) == set(CONTRACTS)


def test_a_bid_in_marks_on_trumps_needs_every_point() -> None:
    rules = hand_rules("standard", Suit.FIVES, Seat.NORTH, HouseRules())
    assert rules.made(35, 5, 35)
    assert not rules.made(41, 6, None)
    assert rules.made(42, 7, None)
