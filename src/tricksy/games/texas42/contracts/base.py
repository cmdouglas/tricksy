"""The contract strategy interface (DESIGN.md §5, "Contract strategies").

Everything that differs between standard play, nello, plunge, sevens and splash sits behind this
protocol, so the trick engine and bidding machine never branch on contract name.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Protocol, runtime_checkable

from ..dominoes import Domino
from ..house_rules import HouseRules, OptionLimits, OptionValue
from ..state import Bid, GameState, Seat, Team, Trick
from ..suits import Trump


@runtime_checkable
class Contract(Protocol):
    """A contract's rules for leading, trump, legal plays and scoring."""

    #: Registry key, and the value stored in events and state.
    name: str

    def validate_bid(self, bid: Bid, hand: tuple[Domino, ...], config: HouseRules) -> None:
        """Reject bids this contract cannot be played on, given the bidder's hand. Raises
        ``IllegalMove`` (doubles-in-hand requirements for plunge and splash live here). Asked when
        the contract is named: in the bid if it needs confirmation, else after the auction."""
        ...

    def option_defaults(self) -> Mapping[str, OptionValue]:
        """The option keys this contract accepts, with the values used when the house does not
        override them (DESIGN.md §5.1). Empty for a contract that takes no options."""
        ...

    def option_limits(self) -> Mapping[str, OptionLimits]:
        """The range of each option in ``option_defaults()``, all of which are whole numbers.
        Checked by ``validate_house_rules``, and shown to clients so a form can offer only these."""
        ...

    def validate_options(self, options: Mapping[str, OptionValue], rules: HouseRules) -> None:
        """This contract's own checks on ``options`` (already merged over ``option_defaults()``)
        against the rest of ``rules``. Every enabled contract's options are within their limits by
        now, so this is only for what limits cannot say. Raises ``RulesError`` for a contradiction
        (DESIGN.md §5.1's "coherent" tier)."""
        ...

    def requires_partner_confirmation(self) -> bool:
        """Whether the bidder's partner must explicitly accept this bid before it goes live
        (plunge). The propose/accept-or-decline exchange is always public regardless, so these are
        the contracts named in the bid. Every other is named only by whoever wins the auction."""
        ...

    def requires_declaration(self) -> bool:
        """Whether the declaring seat must declare something (trump, sit-out) before play."""
        ...

    def declaring_seat(self, state: GameState) -> Seat:
        """Who acts during ``Phase.DECLARING``: the bidder, except for plunge/splash where it is
        the bidder's partner."""
        ...

    def opening_leader(self, state: GameState) -> Seat:
        """Who leads the first trick."""
        ...

    def sits_out(self, state: GameState) -> Seat | None:
        """The seat that sits the hand out, if the contract dictates one (nello)."""
        ...

    def follows_suit(self) -> bool:
        """Whether a lead calls for a suit. If not (sevens), its leader has none to declare."""
        ...

    def legal_plays(
        self, hand: tuple[Domino, ...], trick: Trick, trump: Trump, config: HouseRules
    ) -> tuple[Domino, ...]:
        """Legal plays under this contract, which may replace the default follow-suit rule. Bots
        rely on one thing: whether a tile must be played before another does not depend on what
        else is held."""
        ...

    def trick_winner(self, trick: Trick, trump: Trump, config: HouseRules) -> Seat:
        """Winner of a completed trick under this contract (sevens ranks by pip distance from 7)."""
        ...

    def points_needed(self, bid: Bid) -> int | None:
        """How many of the hand's 42 points the declaring side must take to make ``bid``, or
        ``None`` if this contract is not won on points."""
        ...

    def score_hand(self, state: GameState) -> dict[Team, int] | None:
        """Marks won by each team, or ``None`` while the tricks still to come could change that.

        Asked after every trick: the hand ends at the first answer. It must have one once all seven
        tricks are played, and must not change it had the hand been played on."""
        ...
