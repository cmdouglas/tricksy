"""What gets appended to a game's log, and the way from a move to its events and back.

Event shapes are the persistence contract (invariant 6): once a game of spades has been stored,
changing a field here is a data migration.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from tricksy.games.ids import PlayerId

from .cards import Card
from .moves import Move, PlaceBid, PlayCard
from .state import GameState, HandState, Seat


@dataclass(frozen=True, slots=True)
class HandDealt:
    """Records the deal so a hand can be replayed exactly."""

    hands: tuple[tuple[Seat, tuple[Card, ...]], ...]
    dealer: Seat
    type: Literal["HAND_DEALT"] = "HAND_DEALT"


@dataclass(frozen=True, slots=True)
class BidPlaced:
    actor: PlayerId
    tricks: int
    type: Literal["BID"] = "BID"


@dataclass(frozen=True, slots=True)
class CardPlayed:
    actor: PlayerId
    card: Card
    type: Literal["PLAY_CARD"] = "PLAY_CARD"


type Event = HandDealt | BidPlaced | CardPlayed


def hand_dealt_event(hand: HandState) -> HandDealt:
    """The event for ``hand`` as it was dealt, before anything was played from it."""
    return HandDealt(hands=tuple((seat, hand.hands[seat]) for seat in Seat), dealer=hand.dealer)


def events_for_move(before: GameState, move: Move, after: GameState) -> tuple[Event, ...]:
    """``move``'s own event, and the next deal if it ended a hand. The dealer changes with every
    hand, which is how a new one is told."""
    event: Event
    match move:
        case PlaceBid():
            event = BidPlaced(actor=move.actor, tricks=move.tricks)
        case PlayCard():
            event = CardPlayed(actor=move.actor, card=move.card)
    if after.hand is None or (before.hand and before.hand.dealer == after.hand.dealer):
        return (event,)
    return (event, hand_dealt_event(after.hand))


def move_for_event(event: BidPlaced | CardPlayed) -> Move:
    """The move ``event`` came from. A deal came from none."""
    match event:
        case BidPlaced():
            return PlaceBid(actor=event.actor, tricks=event.tricks)
        case CardPlayed():
            return PlayCard(actor=event.actor, card=event.card)
