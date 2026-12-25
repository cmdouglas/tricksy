"""The bot's choices: always legal, repeatable, right where the right answer is known, and stronger
than what they are built from."""

from __future__ import annotations

import copy
from random import Random
from typing import Any

import pytest

from tricksy.bots.policy import choose
from tricksy.games.texas42.dominoes import parse
from tricksy.games.texas42.game import apply_move
from tricksy.games.texas42.house_rules import HouseRules
from tricksy.games.texas42.moves import DeclareContract, Move, Pass, PlaceBid, PlayDomino
from tricksy.games.texas42.projection import project
from tricksy.games.texas42.state import Seat
from tricksy.games.texas42.suits import Suit

from ..games.texas42._helpers import custom_deal, make_game, player_of
from ._helpers import CONFIGS, random_hand
from .tournament import match, play_by_heuristic, play_randomly, sampled


@pytest.mark.parametrize("config", CONFIGS.values(), ids=CONFIGS)
def test_every_choice_is_one_of_the_legal_moves(config: HouseRules) -> None:
    rng = Random("legal")
    for _ in range(3):
        for state in random_hand("standard", config, rng):
            assert state.to_act is not None
            view = project(state, player_of(state.to_act))
            before = copy.deepcopy(view)
            assert choose(view, config, rng, samples=2) in view["legal_moves"]
            assert view == before


def test_the_same_view_and_seed_give_the_same_move() -> None:
    for state in random_hand("standard", HouseRules(), Random("repeat")):
        assert state.to_act is not None
        view = project(state, player_of(state.to_act))
        first, second = (choose(view, state.config, Random(3), samples=5) for _ in range(2))
        assert first == second


def test_a_seat_with_nothing_to_do_is_an_error() -> None:
    with pytest.raises(ValueError, match="turn"):
        choose({"legal_moves": []}, HouseRules(), Random(0))


def test_a_forced_move_is_made_in_any_phase() -> None:
    only: dict[str, Any] = {"kind": "PASS"}
    assert choose({"legal_moves": [only], "phase": "BIDDING"}, HouseRules(), Random(0)) is only


def _tiles(text: str) -> Any:
    return tuple(parse(tile) for tile in text.split())


@pytest.mark.parametrize("seed", range(5))
def test_an_unbeatable_hand_is_not_thrown_away(seed: int) -> None:
    """East holds the top six trumps and the double six, and has bid 42: every trick is certain if
    trump is led until nobody else has any, and lost by a careless lead."""
    config = HouseRules()
    state = make_game(custom_deal(east=_tiles("4-4 6-4 5-4 4-3 4-2 4-1 6-6")), config=config)
    rng = Random(seed)
    opening: list[Move] = [
        PlaceBid(actor=player_of(Seat.EAST), points=42),
        *(Pass(actor=player_of(seat)) for seat in (Seat.SOUTH, Seat.WEST, Seat.NORTH)),
        DeclareContract(actor=player_of(Seat.EAST), trump=Suit.FOURS),
    ]
    for move in opening:
        state = apply_move(state, move, rng=rng)
    for _ in range(28):
        assert state.to_act is not None
        view = project(state, player_of(state.to_act))
        chosen = choose(view, config, rng, samples=10)
        play = PlayDomino(actor=player_of(state.to_act), domino=parse(chosen["domino"]))
        state = apply_move(state, play, rng=rng)
    assert sum(state.marks.values()) == 1
    assert state.marks[Seat.EAST % 2] == 1  # type: ignore[index]


# Strength. The seeds are fixed, so these cannot flake; the bars sit well below what longer matches
# measure (about +47 and +24 points), so an unrelated change that reshuffles the deals passes too.


def test_the_heuristic_beats_random_play() -> None:
    result = match(play_by_heuristic, play_randomly, deals=300)
    assert result.lead - result.margin > 0.25, result


def test_sampling_beats_the_heuristic_it_is_built_on() -> None:
    result = match(sampled(10), play_by_heuristic, deals=200)
    assert result.lead - result.margin > 0.05, result


def test_a_policy_has_no_lead_over_itself() -> None:
    result = match(play_by_heuristic, play_by_heuristic, deals=50)
    assert result.lead == 0 and result.first == result.second
