"""Bidding and naming trump: sensible on hands where the answer is plain, and always legal.

Its edge over bidding by a rule of thumb is real but a few points wide, so it takes thousands of
deals to see and is measured by hand (``tournament.py``), not here."""

from __future__ import annotations

from dataclasses import replace
from random import Random
from typing import Any

import pytest

from tricksy.bots.texas42.bidding import _game_chance, _rules, _suits, estimate
from tricksy.bots.texas42.policy import choose
from tricksy.bots.texas42.tiles import mask_of
from tricksy.games.texas42.dominoes import Domino, parse
from tricksy.games.texas42.game import apply_move, new_game
from tricksy.games.texas42.house_rules import HouseRules
from tricksy.games.texas42.moves import ConfirmBid, Pass, PlaceBid
from tricksy.games.texas42.projection import project
from tricksy.games.texas42.state import GameState, Phase, Seat, Team
from tricksy.games.texas42.suits import Suit

from ...games.texas42._helpers import PLAYERS, custom_deal, deal, make_game, player_of
from ..tournament import match, play_by_heuristic, play_randomly, sampled, take_turn
from ._helpers import CONFIGS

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
    assert _choose(state)["kind"] == "BID"


#: A hand too weak for trumps can still be a good one for sevens.
_NO_SEVENS = HouseRules(enabled_contracts=HouseRules().enabled_contracts - {"sevens"})


@pytest.mark.parametrize("deal_number", range(12))
def test_a_weak_hand_never_bids_as_a_bluff(deal_number: int) -> None:
    """Pushing the opponents up with a bid we could not make sometimes looks profitable, and with
    few samples it often does by luck. A partner has to be able to believe a bid."""
    config = _NO_SEVENS
    rng = Random(f"weak-{deal_number}")
    while True:
        state = make_game(deal(rng.getrandbits(32)), config=config)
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


#: Nothing that could be made to take a trick, except perhaps by its own lead.
_LOWEST = "1-0 2-0 3-0 2-1 3-1 4-0 0-0"
#: All seven of the tiles nearest to seven pips, which win every trick between them.
_ALL_SEVENS = "6-1 5-2 4-3 6-0 6-2 5-1 5-3"
#: The three sevens alone are nearly always enough, since the others must spend their best on them.
_THREE_SEVENS = "6-1 5-2 4-3 4-4 6-4 5-4 3-0"


@pytest.mark.parametrize(
    ("hand", "contract"), [(_LOWEST, "nello"), (_ALL_SEVENS, "sevens"), (_THREE_SEVENS, "sevens")]
)
def test_a_hand_made_for_a_special_contract_bids_it(hand: str, contract: str) -> None:
    config = HouseRules(enabled_contracts=frozenset({"standard", contract}))
    state = make_game(custom_deal(east=_tiles(hand)), config=config)
    chosen = _choose(state)
    assert (chosen["contract"], chosen["marks"]) == (None, 1)

    state = apply_move(state, _bid(Seat.EAST, 1), rng=Random(0))
    for seat in (Seat.SOUTH, Seat.WEST, Seat.NORTH):
        state = apply_move(state, Pass(actor=player_of(seat)), rng=Random(0))
    assert _choose(state)["contract"] == contract


def test_a_near_certain_hand_bids_marks_on_trumps() -> None:
    """Otherwise a bot's mark bid would always mean a special contract."""
    state = make_game(custom_deal(east=_tiles(_POWERHOUSE)))
    chosen = _choose(state)
    assert (chosen["contract"], chosen["marks"]) == (None, 1)

    state = apply_move(state, _bid(Seat.EAST, 1), rng=Random(0))
    for seat in (Seat.SOUTH, Seat.WEST, Seat.NORTH):
        state = apply_move(state, Pass(actor=player_of(seat)), rng=Random(0))
    declared = _choose(state)
    assert (declared["contract"], declared["trump"]) == ("standard", Suit.FOURS)


def test_a_contract_the_house_does_not_play_is_never_bid_for() -> None:
    config = HouseRules(enabled_contracts=frozenset({"standard"}))
    chosen = _choose(make_game(custom_deal(east=_tiles(_LOWEST)), config=config))
    assert chosen.get("marks") is None


def test_a_plunge_is_proposed_when_far_behind_and_not_again_after_a_refusal() -> None:
    """Even the best plunge hand usually fails, so asking is only worth it when the marks are."""
    hands = custom_deal(east=_tiles(_FOUR_DOUBLES))
    assert _choose(make_game(hands)).get("contract") != "plunge"

    state = make_game(hands, marks={Team.NORTH_SOUTH: 6, Team.EAST_WEST: 2})
    proposal = _choose(state)
    assert (proposal["contract"], proposal["marks"]) == ("plunge", 4)

    state = apply_move(state, _bid(Seat.EAST, 4, "plunge"), rng=Random(0))
    state = apply_move(state, ConfirmBid(actor=player_of(Seat.WEST), accept=False), rng=Random(0))
    assert state.to_act is Seat.EAST
    assert _choose(state).get("contract") != "plunge"


def test_a_partners_mark_bid_is_trusted() -> None:
    """East has bid a mark and West could play nello for two. Most deals would beat East, but
    East has seen its hand and we have not."""
    state = make_game(
        custom_deal(east=_tiles(_RUBBISH), west=_tiles("2-0 3-0 2-1 3-1 4-1 5-0 6-4"))
    )
    state = apply_move(state, _bid(Seat.EAST, 1), rng=Random(0))
    state = apply_move(state, Pass(actor=player_of(Seat.SOUTH)), rng=Random(0))
    assert _choose(state)["kind"] == "PASS"


def _bid(seat: Seat, marks: int, contract: str | None = None) -> PlaceBid:
    return PlaceBid(actor=player_of(seat), contract=contract, marks=marks)


@pytest.mark.parametrize(
    ("hand", "marks"), [(_POWERHOUSE, 2), ("4-4 6-4 5-4 4-3 6-1 5-2 3-0", None)]
)
def test_an_opponents_mark_is_topped_only_by_a_hand_that_takes_everything(
    hand: str, marks: int | None
) -> None:
    """Points cannot beat a mark, so it takes two, and with them all 42 points."""
    state = make_game(custom_deal(south=_tiles(hand)), config=_NO_SEVENS)
    state = apply_move(state, _bid(Seat.EAST, 1), rng=Random(0))
    assert _choose(state).get("marks") == marks


def test_the_estimate_ranks_hands_the_right_way() -> None:
    config = HouseRules()

    def worth(hand: str) -> float:
        return estimate(_rules(Suit.FOURS, Seat.NORTH, config), mask_of(_tiles(hand)))

    assert worth(_RUBBISH) < 25 < 30 < worth("4-4 6-4 5-4 6-6 2-1 3-1 1-0") < worth(_POWERHOUSE)


#: Four doubles and nothing much else: enough to propose a plunge.
_FOUR_DOUBLES = "6-6 5-5 3-3 2-2 6-1 5-0 3-0"


def _asked_to_plunge(partner: str, *, marks: dict[Team, int] | None = None) -> GameState:
    """East has proposed a plunge for four marks and West, holding ``partner``, has to answer."""
    hands = custom_deal(east=_tiles(_FOUR_DOUBLES), west=_tiles(partner))
    plunge = PlaceBid(actor=player_of(Seat.EAST), contract="plunge", marks=4)
    return apply_move(make_game(hands, marks=marks), plunge, rng=Random(0))


def test_a_plunge_is_accepted_with_the_trumps_to_make_it_and_declined_without() -> None:
    assert _choose(_asked_to_plunge("4-4 6-4 5-4 4-3 4-2 4-1 6-5"))["accept"] is True
    assert _choose(_asked_to_plunge("2-0 2-1 3-1 4-0 5-1 6-0 1-0"))["accept"] is False


def test_a_plunge_partner_names_the_suit_it_holds() -> None:
    rng = Random(0)
    state = _asked_to_plunge("4-4 6-4 5-4 4-3 4-2 4-1 6-5")
    state = apply_move(state, ConfirmBid(actor=player_of(Seat.WEST), accept=True), rng=rng)
    for seat in (Seat.SOUTH, Seat.WEST, Seat.NORTH):
        state = apply_move(state, Pass(actor=player_of(seat)), rng=rng)
    assert state.phase is Phase.DECLARING and state.to_act is Seat.WEST
    assert _choose(state)["trump"] == Suit.FOURS


def test_the_chance_of_winning_the_game_follows_the_score() -> None:
    assert _game_chance(3, 3) == 0.5
    assert _game_chance(1, 2) == 0.75
    assert _game_chance(0, 1) == 1 and _game_chance(1, -2) == 0


def _bids_specials(view: Any, rules: HouseRules, rng: Random) -> dict[str, Any]:
    """Somebody who bids a special contract whenever they may, and is otherwise a bot."""
    specials = [
        m
        for m in view["legal_moves"]
        if (m["kind"] == "BID" and m["marks"] is not None)
        or (m["kind"] == "DECLARE_CONTRACT" and m["contract"] != "standard")
    ]
    # A declined proposal comes straight back to the bidder, so do not insist on it for ever.
    if specials and rng.random() < 0.8:
        return rng.choice(specials)
    return choose(view, rules, rng, samples=3)


@pytest.mark.parametrize("config", CONFIGS.values(), ids=CONFIGS)
def test_bots_can_finish_a_game_against_somebody_who_bids_the_special_contracts(
    config: HouseRules,
) -> None:
    config = replace(config, marks_to_win=60)
    rng = Random("specials")
    state = new_game("g-specials", PLAYERS, config, rng=rng)
    contracts = set()
    for _ in range(1500):
        if state.phase is Phase.GAME_OVER:
            break
        seat = state.to_act
        assert seat is not None
        stranger = seat is Seat.EAST
        state = take_turn(state, _bids_specials if stranger else sampled(3), rng)
        if state.hand is not None and state.phase is Phase.PLAYING:
            contracts.add(state.hand.contract)
    assert state.phase is Phase.GAME_OVER
    assert len(contracts) > 2, contracts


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
