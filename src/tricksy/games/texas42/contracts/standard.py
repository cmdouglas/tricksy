"""Standard contract: name trump, then take at least the bid.

A points bid (30-42) is worth one mark. A bid in marks is worth that many, and needs all 42 points.
"""

from __future__ import annotations

from collections.abc import Mapping

from ..dominoes import Domino
from ..house_rules import HouseRules, OptionValue
from ..scoring import MAX_HAND_POINTS, POINT_PER_TRICK, count_of
from ..state import Bid, GameState, Seat, Team, Trick, other_team, team_of
from ..suits import Trump
from ..trick_rules import follow_suit_plays, highest_trump_or_led_suit_wins
from .registry import register


class StandardContract:
    name = "standard"

    def validate_bid(self, bid: Bid, hand: tuple[Domino, ...], config: HouseRules) -> None:
        return None

    def option_defaults(self) -> Mapping[str, OptionValue]:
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

    def legal_plays(
        self, hand: tuple[Domino, ...], trick: Trick, trump: Trump, config: HouseRules
    ) -> tuple[Domino, ...]:
        return follow_suit_plays(hand, trick, trump, config)

    def trick_winner(self, trick: Trick, trump: Trump, config: HouseRules) -> Seat:
        return highest_trump_or_led_suit_wins(trick, trump, config)

    def score_hand(self, state: GameState) -> dict[Team, int]:
        hand = state.hand
        assert hand is not None and hand.declarer is not None
        declarer = hand.declarer
        declaring_team = team_of(declarer)
        winning_bid = next(b for b in hand.bids if b.bidder == declarer and not b.is_pass)
        needed = winning_bid.points if winning_bid.points is not None else MAX_HAND_POINTS
        stake = winning_bid.marks if winning_bid.marks is not None else 1

        declarer_points = sum(
            count_of(tuple(play.domino for play in trick.plays)) + POINT_PER_TRICK
            for trick in hand.completed_tricks
            if trick.winner is not None and team_of(trick.winner) == declaring_team
        )
        if declarer_points >= needed:
            return {declaring_team: stake}
        return {other_team(declaring_team): stake}


register(StandardContract())
