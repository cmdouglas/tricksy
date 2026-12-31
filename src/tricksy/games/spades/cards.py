"""The three decks, and the text notation for a card: ``QS``, ``TH``, ``BJ``, ``LJ``.

A card's *printed* suit is not always the one it plays as. Which cards are spades, and in what
order, depends on the deck, so ask :func:`suit_of` and :func:`strength` and never the card.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import IntEnum, StrEnum
from typing import Final, Literal

DeckName = Literal["standard", "jokers", "jokers_and_deuces"]
DECK_NAMES: Final[tuple[DeckName, ...]] = ("standard", "jokers", "jokers_and_deuces")


class Suit(StrEnum):
    CLUBS = "C"
    DIAMONDS = "D"
    HEARTS = "H"
    SPADES = "S"


class Rank(IntEnum):
    TWO = 2
    THREE = 3
    FOUR = 4
    FIVE = 5
    SIX = 6
    SEVEN = 7
    EIGHT = 8
    NINE = 9
    TEN = 10
    JACK = 11
    QUEEN = 12
    KING = 13
    ACE = 14
    LITTLE_JOKER = 15
    BIG_JOKER = 16


_JOKERS: Final = {"LJ": Rank.LITTLE_JOKER, "BJ": Rank.BIG_JOKER}
_RANKS: Final = {text: rank for text, rank in zip("23456789TJQKA", Rank, strict=False)}
_TEXT: Final = {rank: text for text, rank in (_RANKS | _JOKERS).items()}


@dataclass(frozen=True, slots=True)
class Card:
    """A single card, as printed. A joker is printed as a spade, since it is never anything else."""

    rank: Rank
    suit: Suit

    def __post_init__(self) -> None:
        if self.is_joker and self.suit is not Suit.SPADES:
            raise ValueError(f"a joker is a spade, not one of {self.suit.name}")

    @property
    def is_joker(self) -> bool:
        return self.rank > Rank.ACE

    def __str__(self) -> str:
        return _TEXT[self.rank] if self.is_joker else f"{_TEXT[self.rank]}{self.suit.value}"


BIG_JOKER: Final = Card(Rank.BIG_JOKER, Suit.SPADES)
LITTLE_JOKER: Final = Card(Rank.LITTLE_JOKER, Suit.SPADES)


def parse(text: str) -> Card:
    """Parse a card's notation, in either case."""
    name = text.strip().upper()
    if name in _JOKERS:
        return Card(_JOKERS[name], Suit.SPADES)
    if len(name) == 2 and name[0] in _RANKS and name[1] in Suit:
        return Card(_RANKS[name[0]], Suit(name[1]))
    raise ValueError(f"not a card: {text!r} (expected a rank and a suit, e.g. QS or TH, or BJ, LJ)")


_STANDARD: Final = tuple(Card(rank, suit) for suit in Suit for rank in Rank if rank <= Rank.ACE)
#: The jokers take the place of these, which keeps the deck at 52.
_LEFT_OUT: Final = (Card(Rank.TWO, Suit.CLUBS), Card(Rank.TWO, Suit.HEARTS))
_WITH_JOKERS: Final = (
    *(card for card in _STANDARD if card not in _LEFT_OUT),
    LITTLE_JOKER,
    BIG_JOKER,
)

DECKS: Final[Mapping[DeckName, tuple[Card, ...]]] = {
    "standard": _STANDARD,
    "jokers": _WITH_JOKERS,
    "jokers_and_deuces": _WITH_JOKERS,
}

#: The spades that rank above the ace, lowest first.
_ABOVE_THE_ACE: Final[Mapping[DeckName, tuple[Card, ...]]] = {
    "standard": (),
    "jokers": (Card(Rank.TWO, Suit.SPADES), LITTLE_JOKER, BIG_JOKER),
    "jokers_and_deuces": (
        Card(Rank.TWO, Suit.SPADES),
        Card(Rank.TWO, Suit.DIAMONDS),
        LITTLE_JOKER,
        BIG_JOKER,
    ),
}


def lowest_club(deck: DeckName) -> Card:
    """The 2 of clubs, or the 3 in a deck without it."""
    clubs = [card for card in DECKS[deck] if card.suit is Suit.CLUBS]
    return min(clubs, key=lambda card: card.rank)


def suit_of(card: Card, deck: DeckName) -> Suit:
    """The suit ``card`` plays as, for following as much as for winning."""
    return Suit.SPADES if card in _ABOVE_THE_ACE[deck] else card.suit


def strength(card: Card, deck: DeckName) -> int:
    """How high ``card`` is within the suit it plays as. Means nothing between two suits."""
    above = _ABOVE_THE_ACE[deck]
    return Rank.ACE + 1 + above.index(card) if card in above else card.rank
