"""Playing a hand out quickly, for the reasons 42's simulator gives (DESIGN.md §13.3).

:class:`Table` holds only what every seat can see. The hands are passed alongside it, and
:func:`play_out` shows a :data:`Policy` the table plus the one hand whose turn it is, so a simulated
player cannot peek at the others even by accident.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from tricksy.games.spades.state import TRICKS_PER_HAND

from .cards import Deck


class Table:
    """The public side of a hand in progress. Mutable; :meth:`copy` before trying something."""

    __slots__ = (
        "best",
        "best_seat",
        "bids",
        "broken",
        "deck",
        "led",
        "opening",
        "played",
        "plays_in_trick",
        "taken",
        "to_act",
        "tricks_left",
        "void",
    )

    def __init__(self, deck: Deck, leader: int, bids: Sequence[int], opening: int = 0) -> None:
        self.deck = deck
        #: The one card that may start the hand, as a set of one, or 0 if there is no such rule.
        self.opening = opening
        self.to_act = leader
        #: Tricks bid and taken, by seat.
        self.bids = tuple(bids)
        self.taken = [0, 0, 0, 0]
        self.tricks_left = TRICKS_PER_HAND
        #: Every card played so far, the current trick included.
        self.played = 0
        self.broken = False
        #: Cards each seat has shown it does not hold, by not following suit.
        self.void = [0, 0, 0, 0]
        #: The current trick: the suit led, or 0 when the seat to act leads.
        self.led = 0
        self.plays_in_trick = 0
        self.best = -1
        self.best_seat = -1

    def copy(self) -> Table:
        other = Table.__new__(Table)
        other.deck = self.deck
        other.opening = self.opening
        other.to_act = self.to_act
        other.bids = self.bids
        other.taken = self.taken.copy()
        other.tricks_left = self.tricks_left
        other.played = self.played
        other.broken = self.broken
        other.void = self.void.copy()
        other.led = self.led
        other.plays_in_trick = self.plays_in_trick
        other.best = self.best
        other.best_seat = self.best_seat
        return other

    def legal_plays(self, hand: int) -> int:
        """Those of ``hand`` that the seat to act may play."""
        if self.led:
            return hand & self.led or hand
        if self.opening and not self.played:
            return self.opening
        if self.broken:
            return hand
        return hand & ~self.deck.spades or hand

    def winning(self, cards: int) -> int:
        """Those of ``cards`` that would be the best on the table so far."""
        higher = cards & ~((2 << self.best) - 1)
        return higher & (self.deck.suit_of[self.best] | self.deck.spades)

    def play(self, card: int) -> None:
        """Put a legal card on the table, closing the trick if it is the last."""
        seat = self.to_act
        bit = 1 << card
        self.played |= bit
        spades = self.deck.spades
        if not self.led:
            self.led = self.deck.suit_of[card]
            self.best, self.best_seat = card, seat
        else:
            if not bit & self.led:
                self.void[seat] |= self.led
                if bit & spades:
                    self.broken = True
            if card > self.best and bit & (self.deck.suit_of[self.best] | spades):
                self.best, self.best_seat = card, seat

        self.plays_in_trick += 1
        if self.plays_in_trick < 4:
            self.to_act = (seat + 1) % 4
            return
        self.taken[self.best_seat] += 1
        self.tricks_left -= 1
        self.to_act = self.best_seat
        self.led = 0
        self.plays_in_trick = 0


#: Chooses a legal card for the seat to act, from the public table and that seat's own hand.
type Policy = Callable[[Table, int], int]


def play_out(table: Table, hands: Sequence[int], policy: Policy) -> Table:
    """Play the rest of the hand with ``policy`` in every seat. ``table`` and ``hands`` are left
    alone; the finished table is returned."""
    table = table.copy()
    remaining = list(hands)
    while table.tricks_left:
        seat = table.to_act
        card = policy(table, remaining[seat])
        remaining[seat] &= ~(1 << card)
        table.play(card)
    return table
