from __future__ import annotations

import pytest

from tricksy.games.texas42.bidding import (
    apply_bid,
    apply_confirmation,
    apply_declaration,
    legal_bids,
    legal_declarations,
)
from tricksy.games.texas42.contracts import available
from tricksy.games.texas42.dominoes import Domino
from tricksy.games.texas42.errors import IllegalMove, OutOfTurn
from tricksy.games.texas42.house_rules import HouseRules
from tricksy.games.texas42.moves import ConfirmBid, DeclareContract, Pass, PlaceBid
from tricksy.games.texas42.state import Bid, GameState, PendingBid, Phase, Seat
from tricksy.games.texas42.suits import NUMBER_SUITS, Suit

from ._helpers import custom_deal, deal, make_game, player_of

DOUBLES = tuple(Domino(n, n) for n in range(7))
NO_DOUBLES = (*(Domino(6, n) for n in range(6)), Domino(5, 4))


def test_legal_bids_from_a_fresh_auction_span_thirty_to_forty_two_plus_pass() -> None:
    state = make_game(deal(1))
    bids = legal_bids(state)
    assert Bid(bidder=Seat.EAST, points=30) in bids
    assert Bid(bidder=Seat.EAST, points=42) in bids
    assert Bid(bidder=Seat.EAST) in bids  # pass
    assert Bid(bidder=Seat.EAST, points=29) not in bids
    assert Bid(bidder=Seat.EAST, points=43) not in bids


def test_a_bid_must_strictly_exceed_the_current_high() -> None:
    state = make_game(deal(1))
    state = apply_bid(state, PlaceBid(actor=player_of(Seat.EAST), points=31))
    bids = legal_bids(state)
    assert all(b.is_pass or (b.points or 0) > 31 or b.marks is not None for b in bids)
    assert Bid(bidder=Seat.SOUTH, points=31) not in bids
    assert Bid(bidder=Seat.SOUTH, points=32) in bids


def test_out_of_turn_bid_is_rejected() -> None:
    state = make_game(deal(1))
    with pytest.raises(OutOfTurn):
        apply_bid(state, PlaceBid(actor=player_of(Seat.SOUTH), points=30))


def test_illegal_bid_value_is_rejected() -> None:
    state = make_game(deal(1))
    with pytest.raises(IllegalMove):
        apply_bid(state, PlaceBid(actor=player_of(Seat.EAST), points=29))


def test_bidding_a_disabled_contract_is_rejected() -> None:
    state = make_game(deal(1))  # splash is off by default
    with pytest.raises(IllegalMove):
        apply_bid(state, PlaceBid(actor=player_of(Seat.EAST), contract="splash", marks=2))


def test_plunge_without_enough_doubles_is_rejected() -> None:
    hands = custom_deal(
        north=(
            Domino(0, 0),
            Domino(1, 1),
            Domino(6, 5),
            Domino(6, 4),
            Domino(6, 3),
            Domino(6, 2),
            Domino(6, 1),
        )
    )
    state = make_game(hands, to_act=Seat.NORTH)
    assert Bid(bidder=Seat.NORTH, contract="plunge", marks=4) not in legal_bids(state)
    with pytest.raises(IllegalMove):
        apply_bid(state, PlaceBid(actor=player_of(Seat.NORTH), contract="plunge", marks=4))


def test_a_mark_bid_says_nothing_of_what_it_is_for() -> None:
    """Whatever the hand, the marks on offer are the same and unnamed: only plunge, which the
    partner is asked about, is named (DESIGN.md §12)."""
    config = HouseRules(enabled_contracts=frozenset(available()))
    unnamed = [Bid(bidder=Seat.NORTH, marks=marks) for marks in range(1, 8)]
    for hands in (deal(1), custom_deal(north=DOUBLES)):
        bids = legal_bids(make_game(hands, to_act=Seat.NORTH, config=config))
        assert [b for b in bids if b.marks is not None and b.contract is None] == unnamed
        assert {b.contract for b in bids} <= {None, "plunge"}


@pytest.mark.parametrize("contract", ["nello", "sevens", "splash", "standard"])
def test_a_contract_cannot_be_named_in_the_bid(contract: str) -> None:
    config = HouseRules(enabled_contracts=frozenset(available()))
    state = make_game(custom_deal(north=DOUBLES), to_act=Seat.NORTH, config=config)
    with pytest.raises(IllegalMove):
        apply_bid(state, PlaceBid(actor=player_of(Seat.NORTH), contract=contract, marks=2))


def _won_for_marks(marks: int, *, config: HouseRules, north: tuple[Domino, ...] = ()) -> GameState:
    """North has won the auction for ``marks`` and has not said what for."""
    state = make_game(
        custom_deal(north=north) if north else deal(1),
        dealer=Seat.WEST,
        to_act=Seat.NORTH,
        config=config,
    )
    state = apply_bid(state, PlaceBid(actor=player_of(Seat.NORTH), marks=marks))
    for seat in (Seat.EAST, Seat.SOUTH, Seat.WEST):
        state = apply_bid(state, Pass(actor=player_of(seat)))
    return state


def test_the_winner_of_a_mark_bid_names_any_contract_their_hand_and_bid_allow() -> None:
    config = HouseRules(
        enabled_contracts=frozenset(available()),
        contract_options={"sevens": {"minimum_marks": 3}},
    )
    state = _won_for_marks(2, config=config, north=DOUBLES)
    assert state.phase is Phase.DECLARING and state.to_act is Seat.NORTH
    assert state.hand is not None and state.hand.contract is None

    options = legal_declarations(state)
    # Not sevens, which this table plays for three marks or more, nor plunge, which was not agreed.
    assert {name for name, _ in options} == {"standard", "nello", "nello_low", "splash"}
    assert [trump for name, trump in options if name == "standard"] == list(NUMBER_SUITS)
    assert ("splash", None) in options

    few_doubles = _won_for_marks(2, config=config, north=NO_DOUBLES)
    assert "splash" not in {name for name, _ in legal_declarations(few_doubles)}


def test_naming_nello_opens_play() -> None:
    state = _won_for_marks(1, config=HouseRules())
    nello = DeclareContract(actor=player_of(Seat.NORTH), contract="nello")
    state = apply_declaration(state, nello)
    assert state.phase is Phase.PLAYING and state.to_act is Seat.NORTH
    assert state.hand is not None and state.hand.contract == "nello"


def test_naming_splash_leaves_the_trump_to_the_partner() -> None:
    config = HouseRules(enabled_contracts=frozenset({"standard", "splash"}))
    state = _won_for_marks(2, config=config, north=DOUBLES)
    splash = DeclareContract(actor=player_of(Seat.NORTH), contract="splash")
    state = apply_declaration(state, splash)
    assert state.phase is Phase.DECLARING and state.to_act is Seat.SOUTH
    assert {name for name, _ in legal_declarations(state)} == {"splash"}

    fives = DeclareContract(actor=player_of(Seat.SOUTH), trump=Suit.FIVES)
    state = apply_declaration(state, fives)
    assert state.phase is Phase.PLAYING and state.to_act is Seat.SOUTH
    assert state.hand is not None
    assert (state.hand.contract, state.hand.trump) == ("splash", Suit.FIVES)


@pytest.mark.parametrize(
    ("contract", "trump"),
    [("nello", Suit.FIVES), ("standard", None), (None, None), ("plunge", None), ("splash", None)],
)
def test_what_cannot_be_declared_is_refused(contract: str | None, trump: Suit | None) -> None:
    state = _won_for_marks(4, config=HouseRules())
    move = DeclareContract(actor=player_of(Seat.NORTH), contract=contract, trump=trump)
    with pytest.raises(IllegalMove):
        apply_declaration(state, move)


def test_a_points_bid_can_only_be_played_as_standard() -> None:
    state = make_game(deal(1))
    state = apply_bid(state, PlaceBid(actor=player_of(Seat.EAST), points=42))
    for seat in (Seat.SOUTH, Seat.WEST, Seat.NORTH):
        state = apply_bid(state, Pass(actor=player_of(seat)))
    assert {name for name, _ in legal_declarations(state)} == {"standard"}
    with pytest.raises(IllegalMove):
        apply_declaration(state, DeclareContract(actor=player_of(Seat.EAST), contract="nello"))


def test_the_dealer_may_not_pass_after_three_passes() -> None:
    state = make_game(deal(1))
    state = apply_bid(state, Pass(actor=player_of(Seat.EAST)))
    state = apply_bid(state, Pass(actor=player_of(Seat.SOUTH)))
    state = apply_bid(state, Pass(actor=player_of(Seat.WEST)))
    assert state.to_act is Seat.NORTH
    assert Bid(bidder=Seat.NORTH) not in legal_bids(state)
    with pytest.raises(IllegalMove):
        apply_bid(state, Pass(actor=player_of(Seat.NORTH)))


def test_dealer_forced_bid_settles_the_auction() -> None:
    state = make_game(deal(1))
    state = apply_bid(state, Pass(actor=player_of(Seat.EAST)))
    state = apply_bid(state, Pass(actor=player_of(Seat.SOUTH)))
    state = apply_bid(state, Pass(actor=player_of(Seat.WEST)))
    state = apply_bid(state, PlaceBid(actor=player_of(Seat.NORTH), points=30))
    assert state.phase is Phase.DECLARING
    assert state.hand is not None and state.hand.declarer is Seat.NORTH


def test_plunge_proposal_awaits_partner_confirmation() -> None:
    hands = custom_deal(north=DOUBLES)
    state = make_game(hands, to_act=Seat.NORTH)
    state = apply_bid(state, PlaceBid(actor=player_of(Seat.NORTH), contract="plunge", marks=4))
    assert state.hand is not None
    assert state.hand.pending_bid is not None
    assert state.hand.bids == ()  # not live yet
    assert state.to_act is Seat.SOUTH  # NORTH's partner


def test_declined_plunge_leaves_no_bid_and_the_proposer_acts_again() -> None:
    hands = custom_deal(north=DOUBLES)
    state = make_game(hands, to_act=Seat.NORTH)
    state = apply_bid(state, PlaceBid(actor=player_of(Seat.NORTH), contract="plunge", marks=4))
    state = apply_confirmation(state, ConfirmBid(actor=player_of(Seat.SOUTH), accept=False))
    assert state.hand is not None
    assert state.hand.pending_bid is None
    assert state.hand.bids == ()
    assert state.hand.declined_bids == (PendingBid(Seat.NORTH, "plunge", 4),)
    assert state.to_act is Seat.NORTH

    state = apply_bid(state, PlaceBid(actor=player_of(Seat.NORTH), points=31))
    assert state.hand is not None
    assert state.hand.bids[-1] == Bid(bidder=Seat.NORTH, points=31)
    assert state.to_act is Seat.EAST


def test_accepted_plunge_becomes_a_live_bid_and_the_auction_continues() -> None:
    hands = custom_deal(north=DOUBLES)
    state = make_game(hands, to_act=Seat.NORTH)
    state = apply_bid(state, PlaceBid(actor=player_of(Seat.NORTH), contract="plunge", marks=4))
    state = apply_confirmation(state, ConfirmBid(actor=player_of(Seat.SOUTH), accept=True))
    assert state.hand is not None
    assert state.hand.pending_bid is None
    assert state.hand.bids == (Bid(bidder=Seat.NORTH, contract="plunge", marks=4),)
    assert state.to_act is Seat.EAST


def test_confirmation_out_of_turn_is_rejected() -> None:
    hands = custom_deal(north=DOUBLES)
    state = make_game(hands, to_act=Seat.NORTH)
    state = apply_bid(state, PlaceBid(actor=player_of(Seat.NORTH), contract="plunge", marks=4))
    with pytest.raises(OutOfTurn):
        apply_confirmation(state, ConfirmBid(actor=player_of(Seat.EAST), accept=True))


def test_auction_resolves_to_standard_declaring_seat_is_the_bidder() -> None:
    state = make_game(deal(1))
    state = apply_bid(state, PlaceBid(actor=player_of(Seat.EAST), points=30))
    state = apply_bid(state, Pass(actor=player_of(Seat.SOUTH)))
    state = apply_bid(state, Pass(actor=player_of(Seat.WEST)))
    state = apply_bid(state, Pass(actor=player_of(Seat.NORTH)))
    assert state.phase is Phase.DECLARING
    assert state.hand is not None
    assert state.hand.declarer is Seat.EAST
    assert state.hand.contract == "standard"
    assert state.to_act is Seat.EAST  # bidder declares trump themself


def test_auction_resolves_to_plunge_declaring_seat_is_the_partner() -> None:
    hands = custom_deal(north=DOUBLES)
    state = make_game(hands, to_act=Seat.NORTH)
    state = apply_bid(state, PlaceBid(actor=player_of(Seat.NORTH), contract="plunge", marks=4))
    state = apply_confirmation(state, ConfirmBid(actor=player_of(Seat.SOUTH), accept=True))
    state = apply_bid(state, Pass(actor=player_of(Seat.EAST)))
    state = apply_bid(state, Pass(actor=player_of(Seat.SOUTH)))
    state = apply_bid(state, Pass(actor=player_of(Seat.WEST)))
    assert state.phase is Phase.DECLARING
    assert state.hand is not None and state.hand.declarer is Seat.NORTH
    assert state.to_act is Seat.SOUTH  # bidder's partner declares trump
