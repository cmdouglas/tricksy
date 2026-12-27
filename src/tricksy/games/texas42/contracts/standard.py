"""Standard contract: name trump, then take at least the bid.

A points bid (30-42) is worth one mark. A bid in marks is worth that many, and needs all 42 points.
"""

from __future__ import annotations

from collections.abc import Mapping

from ..dominoes import Domino
from ..house_rules import HouseRules, OptionLimits, OptionValue
from ..scoring import MAX_HAND_POINTS
from ..state import Bid, GameState, Seat, Team, Trick
from ..suits import Trump
from ..trick_rules import follow_suit_plays, highest_trump_or_led_suit_wins
from ._outcome import marks_for, took_points, winning_bid
from .registry import register


class StandardContract:
    name = "standard"

    def validate_bid(self, bid: Bid, hand: tuple[Domino, ...], config: HouseRules) -> None:
        return None

    def option_defaults(self) -> Mapping[str, OptionValue]:
        return {}

    def option_limits(self) -> Mapping[str, OptionLimits]:
        return {}

    def validate_options(self, options: Mapping[str, OptionValue], rules: HouseRules) -> None:
        return None

    def requires_partner_confirmation(self) -> bool:
        return False

    def requires_declaration(self) -> bool:
        return True

    def declaring_seat(self, state: GameState) -> Seat:
        assert state.hand is not None and state.hand.declarer is not None
        return state.hand.declarer

    def opening_leader(self, state: GameState) -> Seat:
        assert state.hand is not None and state.hand.declarer is not None
        return state.hand.declarer

    def sits_out(self, state: GameState) -> Seat | None:
        return None

    def follows_suit(self) -> bool:
        return True

    def legal_plays(
        self, hand: tuple[Domino, ...], trick: Trick, trump: Trump, config: HouseRules
    ) -> tuple[Domino, ...]:
        return follow_suit_plays(hand, trick, trump, config)

    def trick_winner(self, trick: Trick, trump: Trump, config: HouseRules) -> Seat:
        return highest_trump_or_led_suit_wins(trick, trump, config)

    def points_needed(self, bid: Bid) -> int:
        return bid.points if bid.points is not None else MAX_HAND_POINTS

    def score_hand(self, state: GameState) -> dict[Team, int] | None:
        hand = state.hand
        assert hand is not None
        bid = winning_bid(hand)
        stake = bid.marks if bid.marks is not None else 1
        return marks_for(hand, took_points(hand, self.points_needed(bid)), stake)


register(StandardContract())
