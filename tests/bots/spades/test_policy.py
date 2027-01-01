"""The bot's choices: always legal, repeatable, right where the right answer is known, and stronger
than what they are built from."""

from __future__ import annotations

import copy
from dataclasses import asdict
from random import Random
from typing import Any

import pytest

from tricksy.bots import spades
from tricksy.bots.spades.bidding import informed_bids
from tricksy.bots.spades.policy import choose
from tricksy.bots.spades.prospects import win_chance
from tricksy.games.spades.cards import DECK_NAMES, DeckName
from tricksy.games.spades.game import apply_move
from tricksy.games.spades.house_rules import HouseRules
from tricksy.games.spades.moves import PlaceBid
from tricksy.games.spades.projection import project
from tricksy.games.spades.state import GameState, Score, Seat, Team

from ...games.spades._helpers import PLAYERS, bid_all, dealt, started, with_scores
from ._helpers import random_hand
from .tournament import match, play_by_heuristic, play_randomly, report, sampled, take_turn

NS, EW = Team.NORTH_SOUTH, Team.EAST_WEST


def _view(state: GameState) -> dict[str, Any]:
    assert state.to_act is not None
    return project(state, PLAYERS[state.to_act])


@pytest.mark.parametrize("deck", DECK_NAMES)
def test_every_choice_is_one_of_the_legal_moves(deck: DeckName) -> None:
    rng = Random("legal")
    bidding = started(HouseRules(deck=deck))
    for state in (bidding, bid_all(bidding, 3), bid_all(bidding, 0, 4, 0), *random_hand(deck, rng)):
        view = _view(state)
        before = copy.deepcopy(view)
        assert choose(view, state.config, rng, samples=2) in view["legal_moves"]
        assert view == before


def test_the_same_view_and_seed_give_the_same_move() -> None:
    for state in random_hand("standard", Random("repeat")):
        first, second = (choose(_view(state), state.config, Random(3), samples=5) for _ in "ab")
        assert first == second


def test_it_takes_the_house_rules_as_the_api_sends_them() -> None:
    state = started(HouseRules(nil=False, losing_score=-200, deck="jokers"))
    view = _view(state)
    assert spades.choose(view, asdict(state.config), Random(0)) in view["legal_moves"]


def test_a_seat_with_nothing_to_do_is_an_error() -> None:
    with pytest.raises(ValueError, match="turn"):
        choose({"legal_moves": []}, HouseRules(), Random(0))


# East is the first to bid and to lead.


@pytest.mark.parametrize(
    ("hand", "least", "most"),
    [
        ("AS KS QS JS TS 9S 8S AH KH AD KD AC KC", 11, 13),
        ("AS KS QS 5S 4S AH KH 3H 2H AD 4D 3D 2C", 6, 8),
        ("2S 3S 2H 3H 4H 6H 2D 3D 5D 2C 3C 4C 7C", 0, 0),
        ("KS 4S 3S JH 9H 6H 5H QD 8D 6D JC 9C 4C", 1, 2),
    ],
)
def test_a_bid_is_what_the_hand_is_worth(hand: str, least: int, most: int) -> None:
    state = dealt(east=hand)
    for seed in range(3):
        bid = choose(_view(state), state.config, Random(seed))["tricks"]
        assert least <= bid <= most


def _behind(theirs: int, ours: int = 0, **pinned: str) -> GameState:
    """East to bid, behind by enough to do it blind."""
    state = dealt(HouseRules(blind_nil_behind=100), **pinned)
    return with_scores(state, Score(theirs), Score(ours))


def test_a_hand_that_is_hidden_is_not_what_decides() -> None:
    """The view does not hold it, so the best and the worst of hands get the same answer."""
    answers = [
        choose(_view(_behind(300, east=hand)), HouseRules(blind_nil_behind=100), Random(1))
        for hand in (
            "AS KS QS JS TS 9S 8S AH KH AD KD AC KC",
            "2S 3S 2H 3H 4H 6H 2D 3D 5D 2C 3C 4C 7C",
        )
    ]
    assert answers[0] == answers[1]


def test_blind_nil_is_for_when_it_can_save_the_game() -> None:
    """200 points win from 350, if the others are about to get home. From the start of a game they
    are not worth the risk."""
    config = HouseRules(blind_nil_behind=100)
    early, late = (
        [choose(_view(_behind(*scores)), config, Random(seed))["kind"] for seed in range(4)]
        for scores in ((100, 0), (480, 350))
    )
    assert early == ["LOOK"] * 4
    assert late == ["BID"] * 4


def test_a_blind_nil_says_nothing_about_the_hand_behind_it() -> None:
    state = apply_move(_behind(490), PlaceBid(PLAYERS[Seat.EAST], 0, blind=True), rng=Random(0))
    assert informed_bids(_view(state)) == [-1, -1, -1, -1]
    assert informed_bids(_view(bid_all(started(), 0))) == [-1, 0, -1, -1]


def test_a_whole_hand_where_the_lowest_club_leads() -> None:
    state, rng = started(HouseRules(lowest_club_leads=True)), Random(0)
    while state.last_hand is None:
        state = take_turn(state, sampled(4), rng)
    assert str(state.last_hand.tricks[0].plays[0].card) == "2C"


def test_no_nil_where_the_rules_have_none() -> None:
    state = dealt(HouseRules(nil=False), east="2S 3S 2H 3H 4H 6H 2D 3D 5D 2C 3C 4C 7C")
    assert choose(_view(state), state.config, Random(0))["tricks"] == 1


def _bids(ours: int, theirs: int, hand: str) -> list[int]:
    state = with_scores(dealt(east=hand), Score(theirs), Score(ours))
    return [choose(_view(state), state.config, Random(seed))["tricks"] for seed in range(5)]


def test_the_score_decides_a_doubtful_nil() -> None:
    hand = "QS 5S 3S KH 8H 4H 2H 9D 6D 3D TC 6C 2C"
    assert _bids(ours=200, theirs=470, hand=hand).count(0) >= 3
    assert 0 not in _bids(ours=480, theirs=300, hand=hand)


def test_a_hopeless_score_is_no_reason_to_bid_what_cannot_be_made() -> None:
    """A partner takes a bid at its word. This hand is worth about one trick."""
    assert max(_bids(ours=200, theirs=470, hand="JS 7S 3S QH 8H 4H 2H TD 6D 3D KC 6C 2C")) <= 2


def test_a_safe_nil_is_kept() -> None:
    for seed in range(3):
        state = dealt(east="2S 3S 2H 3H 4H 6H 2D 3D 5D 2C 3C 4C 7C")
        state = bid_all(state, 0, 4, 4, 4)
        rng = Random(seed)
        while state.last_hand is None:
            state = take_turn(state, sampled(10), rng)
        assert all(trick.winner is not Seat.EAST for trick in state.last_hand.tricks)


def test_the_chance_of_winning_follows_the_score() -> None:
    config = HouseRules(losing_score=-200)

    def chance(ours: Score, theirs: Score) -> float:
        both = win_chance({NS: ours, EW: theirs}, NS, config)
        assert both + win_chance({NS: ours, EW: theirs}, EW, config) == pytest.approx(1)
        return both

    level = chance(Score(200), Score(200))
    assert level == pytest.approx(0.5)
    assert chance(Score(200, bags=9), Score(200)) < level < chance(Score(260), Score(200))
    # The same lead says more with less of the game to go.
    assert chance(Score(460), Score(400)) > chance(Score(160), Score(100))
    assert chance(Score(500), Score(490)) == 1
    assert chance(Score(-200), Score(-190)) == 0
    # Level at the target plays on.
    assert chance(Score(510), Score(510)) == pytest.approx(0.5)


# Strength. The seeds are fixed, so these cannot flake; the bars sit well below what longer matches
# measure, so an unrelated change that reshuffles the deals passes too.


def test_the_heuristic_beats_random_play() -> None:
    result = match(play_by_heuristic, play_randomly, deals=150)
    assert result.lead - result.margin > 15, result


def test_sampling_beats_the_heuristic_it_is_built_on() -> None:
    result = match(sampled(40), play_by_heuristic, deals=60)
    assert result.lead - result.margin > 0, result


def test_a_side_takes_about_what_it_bids() -> None:
    found = report(sampled(8), deals=40)
    assert abs(found["took"] - found["bid"]) < 1.25, found
    assert found["made"] > 0.65, found


def test_a_policy_has_no_lead_over_itself() -> None:
    result = match(play_by_heuristic, play_by_heuristic, deals=20)
    assert result.lead == 0 and result.first == result.second
