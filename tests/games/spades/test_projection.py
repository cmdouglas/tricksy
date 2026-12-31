"""``project`` is the only gate for hidden information (invariant 5), so this walks whole games
looking for a card its player should not see."""

from __future__ import annotations

import json
from dataclasses import replace
from itertools import pairwise
from random import Random

import pytest

from tricksy.games.errors import GameNotOver
from tricksy.games.spades.cards import DECK_NAMES, DECKS, DeckName, parse
from tricksy.games.spades.events import BidPlaced, HandDealt
from tricksy.games.spades.game import apply_move
from tricksy.games.spades.house_rules import HouseRules
from tricksy.games.spades.moves import LookAtHand, PlaceBid, PlayCard
from tricksy.games.spades.projection import project, review
from tricksy.games.spades.state import Score, Seat

from ._helpers import PLAYERS, bid_all, dealt, random_game, started, strings_in, with_scores

SHORT = HouseRules(points_to_win=100, losing_score=-100)
_CARDS = {str(card) for card in DECKS["standard"]}


@pytest.mark.parametrize("deck", DECK_NAMES)
def test_no_card_another_player_holds_is_ever_shown(deck: DeckName) -> None:
    states, _ = random_game(replace(SHORT, deck=deck), seed=1)
    for state in states:
        for seat in Seat:
            view = project(state, PLAYERS[seat])
            # The last hand used the same 52 cards, so it is checked on its own below.
            last = view.pop("last_hand")
            if state.hand is not None:
                others = {
                    str(card)
                    for other, held in state.hand.hands.items()
                    if other is not seat
                    for card in held
                }
                assert not others & set(strings_in(view))
                assert view["hand"] == [str(card) for card in state.hand.hands[seat]]
            if last is not None:
                assert set(last) == {"dealer", "bids", "completed_tricks", "results"}
                assert len(list(strings_in(last))) == 52


def test_a_view_is_plain_data() -> None:
    for state in random_game(SHORT, seed=2)[0]:
        view = project(state, "north")
        assert json.loads(json.dumps(view)) == view


def test_every_legal_move_shown_can_be_sent_back_and_only_to_the_player_to_act() -> None:
    for state in random_game(SHORT, seed=3)[0][:120]:
        for seat in Seat:
            moves = project(state, PLAYERS[seat])["legal_moves"]
            assert bool(moves) is (seat is state.to_act)
            for shown in moves:
                move = (
                    PlaceBid(PLAYERS[seat], shown["tricks"], shown["blind"])
                    if shown["kind"] == "BID"
                    else PlayCard(PLAYERS[seat], parse(shown["card"]))
                )
                apply_move(state, move, rng=Random(0))


def test_what_the_view_says_partway_through_a_hand() -> None:
    state = bid_all(dealt(east="AH KS 3D", south="2S"), 4, 0, 3, 2)
    state = apply_move(state, PlayCard("east", parse("AH")), rng=Random(0))
    view = project(state, "east")
    assert view["bids"] == [
        {"seat": 1, "tricks": 4, "blind": False},
        {"seat": 2, "tricks": 0, "blind": False},
        {"seat": 3, "tricks": 3, "blind": False},
        {"seat": 0, "tricks": 2, "blind": False},
    ]
    assert (view["phase"], view["seat"], view["dealer"], view["to_act"]) == ("PLAYING", 1, 0, 2)
    assert view["scores"]["north_south"] == {"points": 0, "bags": 0}
    assert view["current_trick"] == {"plays": [{"seat": 1, "card": "AH"}], "winner": None}
    assert view["spades_broken"] is False
    assert view["last_hand"] is None


def test_a_player_who_may_bid_blind_nil_is_not_shown_their_own_hand() -> None:
    config = HouseRules(blind_nil_behind=100)
    state = with_scores(started(config), Score(100), Score(0))

    def hidden_from() -> list[bool]:
        views = [project(state, PLAYERS[seat]) for seat in Seat]
        for view in views:
            assert (view["hand"] is None) == view["hand_is_hidden"]
            assert not (view["hand_is_hidden"] and _CARDS & set(strings_in(view)))
        return [view["hand_is_hidden"] for view in views]

    # East and West are behind. Each sees their hand once they have bid or looked, and not before.
    assert hidden_from() == [False, True, False, True]
    assert project(state, "east")["legal_moves"] == [
        {"kind": "LOOK"},
        {"kind": "BID", "tricks": 0, "blind": True},
    ]
    state = apply_move(state, LookAtHand("east"), rng=Random(0))
    assert hidden_from() == [False, False, False, True]
    state = bid_all(state, 3, 3)
    assert hidden_from() == [False, False, False, True]
    state = apply_move(state, PlaceBid("west", 0, blind=True), rng=Random(0))
    assert hidden_from() == [False] * 4


def test_a_stranger_has_no_view() -> None:
    with pytest.raises(KeyError):
        project(started(), "stranger")


def test_a_review_shows_every_hand_as_it_was_played() -> None:
    states, log = random_game(SHORT, seed=4)
    hands = review(states[-1], log)
    assert len(hands) >= 2

    deals = [event for event in log if isinstance(event, HandDealt)]
    lasts = [
        project(after, "north")["last_hand"]
        for before, after in pairwise(states)
        if after.last_hand is not before.last_hand
    ]
    starts = [
        project(state, "north")["scores"]
        for state in states
        if state.hand is not None and not state.hand.bids
    ]
    for hand, deal, last, scores in zip(hands, deals, lasts, starts, strict=True):
        assert hand.pop("hands") == [[str(card) for card in held] for _, held in deal.hands]
        assert hand.pop("scores") == scores
        assert hand == last


def test_a_review_waits_for_the_end() -> None:
    states, log = random_game(SHORT, seed=4)
    with pytest.raises(GameNotOver):
        review(states[-2], log)


def test_a_review_does_not_judge_the_moves() -> None:
    """So that correcting a rule never locks an old game out."""
    states, log = random_game(SHORT, seed=4)
    first = next(i for i, event in enumerate(log) if isinstance(event, BidPlaced))
    bid = log[first]
    assert isinstance(bid, BidPlaced)
    log[first] = replace(bid, tricks=14)
    assert review(states[-1], log)[0]["bids"][0]["tricks"] == 14
