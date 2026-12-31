"""Cards as small integers, and sets of cards as bitmasks.

A card's number depends on the deck, because the deck decides which cards are spades and how they
rank. Each suit has a run of numbers in order of strength, and the spades come last, so a card beats
the best one on the table exactly when its number is higher and it follows that suit or is a spade.
"""

from __future__ import annotations

from collections.abc import Iterable
from functools import lru_cache
from typing import Final

from tricksy.games.spades.cards import DECKS, DeckName, Suit, lowest_club, parse, strength, suit_of

from .. import sampler

ALL_CARDS: Final = (1 << 52) - 1
_SUITS: Final = (Suit.CLUBS, Suit.DIAMONDS, Suit.HEARTS, Suit.SPADES)


class Deck:
    """The numbering for one deck. Get it from :func:`deck_named`."""

    def __init__(self, name: DeckName) -> None:
        ordered = sorted(
            DECKS[name], key=lambda card: (_SUITS.index(suit_of(card, name)), strength(card, name))
        )
        #: Each card's notation, by number.
        self.names = tuple(str(card) for card in ordered)
        self._numbers = {card: number for number, card in enumerate(self.names)}
        #: The cards of each suit, spades last.
        self.suits = tuple(
            sampler.mask_of(n for n, card in enumerate(ordered) if suit_of(card, name) is suit)
            for suit in _SUITS
        )
        self.spades = self.suits[-1]
        #: The card that leads the first trick, if the house rules say that one does.
        self.lowest_club = 1 << self.number_of(str(lowest_club(name)))
        #: Every card of the same suit, by number.
        self.suit_of = tuple(next(s for s in self.suits if s >> n & 1) for n in range(52))
        #: The higher cards of the same suit, by number.
        self.above = tuple(self.suit_of[n] & ~((2 << n) - 1) for n in range(52))

    def number_of(self, card: str) -> int:
        return self._numbers[str(parse(card))]

    def mask_of(self, cards: Iterable[str]) -> int:
        return sampler.mask_of(map(self.number_of, cards))


deck_named = lru_cache(maxsize=None)(Deck)
