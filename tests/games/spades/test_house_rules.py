from __future__ import annotations

from typing import Any

import pytest

from tricksy.games.spades.house_rules import LIMITS, HouseRules


def test_the_defaults() -> None:
    assert HouseRules() == HouseRules(
        points_to_win=500,
        nil=True,
        bags_per_penalty=10,
        bag_penalty=100,
        losing_score=None,
        deck="standard",
        lowest_club_leads=False,
        blind_nil_behind=None,
    )


@pytest.mark.parametrize("name", LIMITS)
def test_a_number_may_reach_its_limits_and_not_pass_them(name: str) -> None:
    least, most = LIMITS[name]
    for value in (least, most):
        assert getattr(_rules(name, value), name) == value
    for value in (least - 1, most + 1):
        with pytest.raises(ValueError, match=name):
            _rules(name, value)


def test_only_the_losing_score_may_be_left_out() -> None:
    assert HouseRules(losing_score=None).losing_score is None


def test_an_unknown_deck_is_refused() -> None:
    with pytest.raises(ValueError, match="deck"):
        _rules("deck", "pinochle")


def _rules(name: str, value: Any) -> HouseRules:
    return HouseRules(**{name: value})
