"""Sevens: no trump and no suits. Everybody must play their tile closest to seven pips, whatever was
led, and the closest wins the trick, ties going to whichever tied tile was played earliest
(DESIGN.md §12).

A player only ever chooses between tiles equally close. Like nello, this is an all-or-nothing marks
contract - the declaring side must take every trick to make the bid - but all four seats play; there
is no partner sit-out.
"""

from __future__ import annotations

from collections.abc import Mapping

from ..dominoes import Domino
from ..errors import IllegalMove
from ..house_rules import MARKS_LIMITS, HouseRules, OptionLimits, OptionValue
from ..state import Bid, GameState, Seat, Team, Trick
from ..suits import Trump
from ._outcome import marks_for, winning_bid, won_every_trick
from .registry import register

_OPTION_DEFAULTS: Mapping[str, OptionValue] = {"minimum_marks": 1}


def _distance(domino: Domino) -> int:
    return abs(7 - domino.pips)


class SevensContract:
    name = "sevens"

    def option_defaults(self) -> Mapping[str, OptionValue]:
        return _OPTION_DEFAULTS

    def option_limits(self) -> Mapping[str, OptionLimits]:
        return {"minimum_marks": MARKS_LIMITS}

    def validate_options(self, options: Mapping[str, OptionValue], rules: HouseRules) -> None:
        """Nothing beyond the limits."""

    def validate_bid(self, bid: Bid, hand: tuple[Domino, ...], config: HouseRules) -> None:
        minimum_marks = config.options_for("sevens", self.option_defaults())["minimum_marks"]
        assert isinstance(minimum_marks, int)
        if bid.marks is None or bid.marks < minimum_marks:
            raise IllegalMove(f"sevens must be bid at {minimum_marks}+ marks")

    def requires_partner_confirmation(self) -> bool:
        return False

    def requires_declaration(self) -> bool:
        return False

    def declaring_seat(self, state: GameState) -> Seat:
        raise AssertionError("sevens has no declaration step")

    def opening_leader(self, state: GameState) -> Seat:
        assert state.hand is not None and state.hand.declarer is not None
        return state.hand.declarer

    def sits_out(self, state: GameState) -> Seat | None:
        return None

    def follows_suit(self) -> bool:
        return False

    def legal_plays(
        self, hand: tuple[Domino, ...], trick: Trick, trump: Trump, config: HouseRules
    ) -> tuple[Domino, ...]:
        """The tiles closest to seven, leading or not."""
        nearest = min(map(_distance, hand))
        return tuple(domino for domino in hand if _distance(domino) == nearest)

    def trick_winner(self, trick: Trick, trump: Trump, config: HouseRules) -> Seat:
        """Closest to seven pips wins, and `min` keeps the earliest of those that tie."""
        assert trick.plays, "trick_winner called on an empty trick"
        return min(trick.plays, key=lambda play: _distance(play.domino)).seat

    def points_needed(self, bid: Bid) -> int | None:
        return None

    def score_hand(self, state: GameState) -> dict[Team, int] | None:
        hand = state.hand
        assert hand is not None
        bid = winning_bid(hand)
        assert bid.marks is not None
        return marks_for(hand, won_every_trick(hand), bid.marks)


register(SevensContract())
