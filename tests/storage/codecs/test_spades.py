"""Every state and event of whole games of spades survives being written down and read back."""

from __future__ import annotations

import json
from typing import Any

import pytest

from tricksy.games.spades.cards import DECK_NAMES, DeckName
from tricksy.games.spades.house_rules import HouseRules
from tricksy.storage.codecs.spades import (
    decode_event,
    decode_game_state,
    decode_house_rules,
    encode_event,
    encode_game_state,
    encode_house_rules,
)

from ...games.spades._helpers import random_game


def _stored(data: dict[str, Any]) -> Any:
    """As plain data, which fails if an engine's own type was left in it."""
    return json.loads(json.dumps(data))


@pytest.mark.parametrize("deck", DECK_NAMES)
def test_a_whole_game_round_trips(deck: DeckName) -> None:
    config = HouseRules(points_to_win=200, losing_score=-200, deck=deck, blind_nil_behind=50)
    states, log = random_game(config, seed=6)

    assert len(states) > 2 * 56, "a hand has to follow another, for last_hand"
    for state in states:
        assert decode_game_state(_stored(encode_game_state(state))) == state
    for event in log:
        assert decode_event(_stored(encode_event(event))) == event


@pytest.mark.parametrize(
    "rules",
    [
        HouseRules(),
        HouseRules(
            points_to_win=300,
            nil=False,
            bags_per_penalty=5,
            bag_penalty=0,
            losing_score=-100,
            deck="jokers_and_deuces",
            lowest_club_leads=True,
            blind_nil_behind=0,
        ),
    ],
)
def test_house_rules_round_trip(rules: HouseRules) -> None:
    assert decode_house_rules(_stored(encode_house_rules(rules))) == rules


def test_rules_stored_before_a_rule_was_added_have_it_off() -> None:
    stored = _stored(encode_house_rules(HouseRules()))
    del stored["lowest_club_leads"], stored["blind_nil_behind"]
    assert decode_house_rules(stored) == HouseRules()


def test_a_game_stored_before_blind_nil_still_opens() -> None:
    states, log = random_game(HouseRules(points_to_win=100, losing_score=-100), seed=1)
    for state in states:
        stored = _stored(encode_game_state(state))
        for hand in (stored["hand"], stored["last_hand"]):
            for bid in hand["bids"] if hand else ():
                del bid["blind"]
        if stored["hand"]:
            del stored["hand"]["has_looked"]
        assert decode_game_state(stored) == state
    bid = next(event for event in log if event.type == "BID")
    stored = _stored(encode_event(bid))
    del stored["blind"]
    assert decode_event(stored) == bid


def test_an_unknown_event_is_refused() -> None:
    with pytest.raises(ValueError, match="unknown event type"):
        decode_event({"type": "PASS"})
