"""Bidding and naming trump: sensible on hands where the answer is plain, and always legal.

Its edge over bidding by a rule of thumb is real but a few points wide, so it takes thousands of
deals to see and is measured by hand (``tournament.py``), not here."""

from __future__ import annotations

from dataclasses import replace
from random import Random
from typing import Any

import pytest

from tricksy.bots.bidding import _rules, _suits, estimate
from tricksy.bots.policy import choose
from tricksy.bots.tiles import mask_of
from tricksy.games.texas42.dominoes import Domino, parse
from tricksy.games.texas42.game import apply_move, new_game
from tricksy.games.texas42.house_rules import HouseRules
from tricksy.games.texas42.moves import Pass, PlaceBid
from tricksy.games.texas42.projection import project
from tricksy.games.texas42.state import GameState, Phase, Seat
from tricksy.games.texas42.suits import Suit

from ..games.texas42._helpers import PLAYERS, custom_deal, deal, make_game, player_of
from ._helpers import CONFIGS
from .tournament import match, play_by_heuristic, play_randomly, sampled, take_turn

#: Fours from the top, and the double six.
_POWERHOUSE = "4-4 6-4 5-4 4-3 4-2 4-1 6-6"
#: No suit longer than two and nothing that wins.
_RUBBISH = "6-2 5-1 4-0 3-2 6-3 5-4 1-0"


def _tiles(text: str) -> tuple[Domino, ...]:
    return tuple(parse(tile) for tile in text.split())


def _choose(state: GameState, seed: int = 0) -> dict[str, Any]:
    assert state.to_act is not None
    return choose(project(state, player_of(state.to_act)), state.config, Random(seed))


def test_a_hopeless_hand_passes() -> None:
    state = make_game(custom_deal(east=_tiles(_RUBBISH)))
    assert _choose(state)["kind"] == "PASS"


def test_a_certain_hand_bids_and_names_its_suit() -> None:
    state = make_game(custom_deal(east=_tiles(_POWERHOUSE)))
    bid = _choose(state)
    assert bid["kind"] == "BID" and bid["contract"] is None

    rng = Random(0)
    state = apply_move(state, PlaceBid(actor=player_of(Seat.EAST), points=42), rng=rng)
    for seat in (Seat.SOUTH, Seat.WEST, Seat.NORTH):
        state = apply_move(state, Pass(actor=player_of(seat)), rng=rng)
    assert _choose(state)["trump"] == Suit.FOURS


def test_a_certain_hand_outbids_an_opponent() -> None:
    state = make_game(custom_deal(north=_tiles(_POWERHOUSE)))
    rng = Random(0)
    state = apply_move(state, PlaceBid(actor=player_of(Seat.EAST), points=34), rng=rng)
    for seat in (Seat.SOUTH, Seat.WEST):
        state = apply_move(state, Pass(actor=player_of(seat)), rng=rng)
    assert _choose(state)["points"] > 34


@pytest.mark.parametrize("deal_number", range(12))
def test_a_weak_hand_never_bids_as_a_bluff(deal_number: int) -> None:
    """Pushing the opponents up with a bid we could not make sometimes looks profitable, and with
    few samples it often does by luck. A partner has to be able to believe a bid."""
    config = HouseRules()
    rng = Random(f"weak-{deal_number}")
    while True:
        state = make_game(deal(rng.getrandbits(32)))
        assert state.hand is not None
        hand = mask_of(state.hand.hands[Seat.EAST])
        if max(estimate(_rules(suit, Seat.EAST, config), hand) for suit in _suits(config)) < 25:
            break
    assert _choose(state, seed=deal_number)["kind"] == "PASS"


def test_a_dealer_everyone_passed_to_bids_the_minimum_on_a_poor_hand() -> None:
    state = make_game(custom_deal(north=_tiles(_RUBBISH)))
    for seat in (Seat.EAST, Seat.SOUTH, Seat.WEST):
        state = apply_move(state, Pass(actor=player_of(seat)), rng=Random(0))
    assert _choose(state)["points"] == 30


def test_a_mark_bid_cannot_be_topped_with_points_so_the_bot_passes() -> None:
    state = make_game(custom_deal(south=_tiles(_POWERHOUSE)))
    nello = PlaceBid(actor=player_of(Seat.EAST), contract="nello", marks=1)
    state = apply_move(state, nello, rng=Random(0))
    assert _choose(state)["kind"] == "PASS"


def test_the_estimate_ranks_hands_the_right_way() -> None:
    config = HouseRules()

    def worth(hand: str) -> float:
        return estimate(_rules(Suit.FOURS, Seat.NORTH, config), mask_of(_tiles(hand)))

    assert worth(_RUBBISH) < 25 < 30 < worth("4-4 6-4 5-4 6-6 2-1 3-1 1-0") < worth(_POWERHOUSE)


@pytest.mark.parametrize("config", CONFIGS.values(), ids=CONFIGS)
def test_a_whole_game_can_be_played_under_any_house_rules(config: HouseRules) -> None:
    """Four bots from the first deal to the last trick. ``take_turn`` fails on any choice that is
    not one of the legal moves."""
    config = replace(config, marks_to_win=2)
    rng = Random("whole-game")
    state = new_game("g-whole", PLAYERS, config, rng=rng)

    def bot(view: Any, rules: HouseRules, rng: Random) -> dict[str, Any]:
        return choose(view, rules, rng, samples=5)

    for _ in range(400):
        if state.phase is Phase.GAME_OVER:
            break
        state = take_turn(state, bot, rng)
    assert state.phase is Phase.GAME_OVER


def test_bidding_beats_bidding_at_random() -> None:
    result = match(
        sampled(3), play_randomly, deals=60, auction=True, cards=play_by_heuristic, seed="bids"
    )
    assert result.lead - result.margin > 0.1, result
