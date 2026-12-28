"""``projection.review`` over the logs of real games. Not beside the engine's own tests, because
what turns moves into a log belongs to storage."""

from __future__ import annotations

from dataclasses import replace
from itertools import pairwise
from random import Random

import pytest

from tricksy.games.texas42 import contracts
from tricksy.games.texas42.errors import GameNotOver, IllegalMove
from tricksy.games.texas42.events import DominoPlayed, Event, HandDealt
from tricksy.games.texas42.game import new_game
from tricksy.games.texas42.house_rules import HouseRules
from tricksy.games.texas42.moves import Move
from tricksy.games.texas42.projection import project, review
from tricksy.games.texas42.state import GameState, Phase
from tricksy.storage.events import events_for_move, hand_dealt_event
from tricksy.storage.replay import replay

from ..games.texas42._helpers import PLAYERS, drive_to_game_over, prefer_contract

RULES = HouseRules(
    enabled_contracts=frozenset(contracts.available()),
    contract_options={"plunge": {"minimum_doubles": 0}, "splash": {"minimum_doubles": 0}},
    marks_to_win=5,
    allow_declared_lead="always",
)


def _play(contract: str | None, seed: int = 1) -> tuple[list[Event], list[GameState]]:
    """A whole game, of one contract where possible or else of random moves."""
    rng = Random(seed)
    state = new_game("g", PLAYERS, RULES, rng=rng)
    assert state.hand is not None
    events: list[Event] = [hand_dealt_event(state.hand)]
    states = [state]

    def record(before: GameState, move: Move, after: GameState) -> None:
        events.extend(events_for_move(before, move, after))
        states.append(after)

    choose = prefer_contract(contract) if contract else lambda _, options: rng.choice(options)
    drive_to_game_over(state, choose, rng, on_transition=record, max_moves=5000)
    return events, states


@pytest.mark.parametrize(
    ("contract", "seed"),
    [*((name, 1) for name in sorted(contracts.available())), *((None, seed) for seed in range(8))],
)
def test_a_review_agrees_with_the_game_as_it_was_played(contract: str | None, seed: int) -> None:
    """Each hand is compared with the ``last_hand`` that everybody was shown when it ended."""
    events, states = _play(contract, seed)
    shown = [
        project(after, "north")["last_hand"]
        for before, after in pairwise(states)
        if after.last_hand is not before.last_hand
    ]
    deals = [event for event in events if isinstance(event, HandDealt)]

    hands = review(states[-1], "north", events)

    assert len(hands) == len(shown) == len(deals)
    marks = {"north_south": 0, "east_west": 0}
    for hand, last_hand, deal in zip(hands, shown, deals, strict=True):
        assert {key: hand[key] for key in last_hand} == last_hand
        assert hand["hands"] == [[str(tile) for tile in tiles] for _, tiles in deal.hands]
        assert hand["marks"] == marks
        marks = {side: marks[side] + hand["marks_won"][side] for side in marks}
    assert marks == project(states[-1], "north")["marks"]


def test_a_refused_plunge_is_not_a_bid() -> None:
    for seed in range(20):
        events, states = _play(None, seed)
        refused = [bid for state in states if state.hand for bid in state.hand.declined_bids]
        if refused:
            break
    declined = [bid for hand in review(states[-1], "east", events) for bid in hand["declined_bids"]]
    assert {(bid["seat"], bid["contract"], bid["marks"]) for bid in declined} == {
        (bid.bidder, bid.contract, bid.marks) for bid in refused
    }


def test_nobody_can_review_a_game_that_is_not_over() -> None:
    events, states = _play("standard")
    for state in states[:-1]:
        with pytest.raises(GameNotOver):
            review(state, "north", events)
    assert states[-1].phase is Phase.GAME_OVER


def test_only_a_player_can_review_a_game() -> None:
    events, states = _play("standard")
    with pytest.raises(KeyError):
        review(states[-1], "stranger", events)


def test_a_game_can_be_reviewed_after_the_rules_change() -> None:
    """Swapping two of a player's plays leaves tiles that they had to play in another order, as
    corrected rules did to sevens. The engine will not play that again, but it is what happened."""
    events, states = _play("sevens")
    end = next((i for i, e in enumerate(events) if i and isinstance(e, HandDealt)), len(events))
    first, *_ = [i for i, e in enumerate(events[:end]) if isinstance(e, DominoPlayed)]
    leader = events[first]
    assert isinstance(leader, DominoPlayed)
    deal = events[0]
    assert isinstance(deal, HandDealt)
    held = next(tiles for seat, tiles in deal.hands if PLAYERS[seat] == leader.actor)
    furthest = max(held, key=lambda tile: abs(7 - sum(map(int, str(tile).split("-")))))
    events[first] = replace(leader, domino=furthest)

    with pytest.raises(IllegalMove):
        replay("g", PLAYERS, RULES, events)
    # A log cut after that trick would not be decided, so the rest of the hand is as it was.
    hand = review(states[-1], "north", events)[0]
    assert hand["completed_tricks"][0]["plays"][0]["domino"] == str(furthest)
