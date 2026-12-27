"""Playing a hand out quickly (DESIGN.md §13.3).

The engine validates every move and builds a new immutable state for it, which is right for the
game of record and too slow for the thousands of imagined hands behind one bot decision. This does
the same arithmetic on mutable integers and trusts its caller to play legally.

:class:`Table` holds only what every seat can see. The hands are passed alongside it, and
:func:`play_out` shows a :data:`Policy` the table plus the one hand whose turn it is, so a simulated
player cannot peek at the others even by accident.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from tricksy.games.texas42.scoring import POINT_PER_TRICK, TRICKS_PER_HAND

from .rules import DECLARED, HandRules, Lead, first_held, opening_plays
from .tiles import COUNTS, tiles_in


class Table:
    """The public side of a hand in progress. Mutable; :meth:`copy` before trying something."""

    __slots__ = (
        "best_seat",
        "best_tile",
        "lead",
        "played",
        "plays_in_trick",
        "points",
        "rules",
        "to_act",
        "trick_points",
        "tricks",
    )

    def __init__(self, rules: HandRules) -> None:
        self.rules = rules
        self.to_act: int = rules.opening_leader
        #: Every tile played so far, the current trick included.
        self.played = 0
        #: Points and tricks taken, indexed by ``Team`` (a seat's parity).
        self.points = [0, 0]
        self.tricks = [0, 0]
        #: The current trick: ``lead`` is ``None`` when the seat to act opens it.
        self.lead: Lead | None = None
        self.plays_in_trick = 0
        self.trick_points = 0
        self.best_tile = -1
        self.best_seat = -1

    def copy(self) -> Table:
        other = Table.__new__(Table)
        other.rules = self.rules
        other.to_act = self.to_act
        other.played = self.played
        other.points = self.points.copy()
        other.tricks = self.tricks.copy()
        other.lead = self.lead
        other.plays_in_trick = self.plays_in_trick
        other.trick_points = self.trick_points
        other.best_tile = self.best_tile
        other.best_seat = self.best_seat
        return other

    @property
    def is_over(self) -> bool:
        return sum(self.tricks) == TRICKS_PER_HAND

    def made(self, bid: int | None) -> bool:
        """Whether the finished hand made its contract, given the points bid if there was one."""
        team = self.rules.declarer % 2
        return self.rules.made(self.points[team], self.tricks[team], bid)

    def legal_plays(self, hand: int) -> list[int]:
        """What the seat to act may play from ``hand``: tile indices, plus ``DECLARED`` for a lead
        that names the tile's low end."""
        if self.lead is not None:
            return tiles_in(first_held(hand, self.lead.order))
        rules = self.rules
        first = self.tricks[0] + self.tricks[1] == 0
        declarable = rules.declarable_first if first else rules.declarable_later
        return opening_plays(first_held(hand, rules.lead_order), declarable)

    def play(self, play: int) -> None:
        """Put a legal play on the table, closing the trick if it is the last."""
        seat = self.to_act
        tile = play - DECLARED if play >= DECLARED else play
        self.played |= 1 << tile
        self.trick_points += COUNTS[tile]

        if self.lead is None:
            self.lead = self.rules.leads[play]
            self.best_tile, self.best_seat = tile, seat
        elif self.lead.beaten_by[self.best_tile] >> tile & 1:
            self.best_tile, self.best_seat = tile, seat

        self.plays_in_trick += 1
        if self.plays_in_trick < self.rules.trick_size:
            self.to_act = self.rules.next_seat[seat]
            return

        winner = self.best_seat
        self.points[winner % 2] += self.trick_points + POINT_PER_TRICK
        self.tricks[winner % 2] += 1
        self.lead = None
        self.plays_in_trick = 0
        self.trick_points = 0
        self.to_act = winner


#: Chooses a legal play for the seat to act, from the public table and that seat's own hand.
type Policy = Callable[[Table, int], int]


def play_out(table: Table, hands: Sequence[int], policy: Policy) -> Table:
    """Play the rest of the hand with ``policy`` in every seat. ``table`` and ``hands`` are left
    alone; the finished table is returned."""
    table = table.copy()
    remaining = list(hands)
    while not table.is_over:
        seat = table.to_act
        play = policy(table, remaining[seat])
        remaining[seat] &= ~(1 << (play - DECLARED if play >= DECLARED else play))
        table.play(play)
    return table
