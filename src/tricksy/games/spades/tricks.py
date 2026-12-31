"""Which cards may be played, and who takes a trick."""

from __future__ import annotations

from collections.abc import Sequence

from .cards import Card, DeckName, Suit, strength, suit_of
from .state import HandState, Seat, Trick


def spades_broken(hand: HandState, deck: DeckName) -> bool:
    """Whether a spade has been played on another suit. Leading one with nothing else to lead does
    not count."""
    return any(
        suit_of(trick.plays[0].card, deck) is not Suit.SPADES
        and any(suit_of(play.card, deck) is Suit.SPADES for play in trick.plays)
        for trick in (*hand.completed_tricks, hand.current_trick)
        if trick.plays
    )


def legal_plays(
    held: Sequence[Card], trick: Trick, deck: DeckName, *, broken: bool
) -> tuple[Card, ...]:
    """The cards in ``held`` that may be played to ``trick``: those that follow suit, or anything if
    none do. Until spades are broken they may be led only from a hand with nothing else."""
    if trick.plays:
        led = suit_of(trick.plays[0].card, deck)
        allowed = tuple(card for card in held if suit_of(card, deck) is led)
    elif broken:
        allowed = ()
    else:
        allowed = tuple(card for card in held if suit_of(card, deck) is not Suit.SPADES)
    return allowed or tuple(held)


def trick_winner(trick: Trick, deck: DeckName) -> Seat:
    """The highest spade takes the trick, or without one the highest card of the suit led."""
    led = suit_of(trick.plays[0].card, deck)
    suits = {suit_of(play.card, deck) for play in trick.plays}
    winning = Suit.SPADES if Suit.SPADES in suits else led
    contenders = [play for play in trick.plays if suit_of(play.card, deck) is winning]
    return max(contenders, key=lambda play: strength(play.card, deck)).seat
