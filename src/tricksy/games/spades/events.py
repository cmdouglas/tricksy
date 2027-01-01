"""What gets appended to a game's log, and the way from a move to its events and back.

Event shapes are the persistence contract (invariant 6): once a game of spades has been stored,
changing a field here is a data migration.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from tricksy.games.ids import PlayerId

from .cards import Card
from .moves import LookAtHand, Move, PlaceBid, PlayCard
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
    blind: bool = False
    type: Literal["BID"] = "BID"


@dataclass(frozen=True, slots=True)
class HandSeen:
    """A player who could have bid blind nil looked at their hand instead."""

    actor: PlayerId
    type: Literal["LOOK"] = "LOOK"


@dataclass(frozen=True, slots=True)
class CardPlayed:
    actor: PlayerId
    card: Card
    type: Literal["PLAY_CARD"] = "PLAY_CARD"


type Event = HandDealt | BidPlaced | HandSeen | CardPlayed


def hand_dealt_event(hand: HandState) -> HandDealt:
    """The event for ``hand`` as it was dealt, before anything was played from it."""
    return HandDealt(hands=tuple((seat, hand.hands[seat]) for seat in Seat), dealer=hand.dealer)


def opening_event(state: GameState) -> HandDealt:
    """The deal a new game began with."""
    assert state.hand is not None
    return hand_dealt_event(state.hand)


def events_for_move(before: GameState, move: Move, after: GameState) -> tuple[Event, ...]:
    """``move``'s own event, and the next deal if it ended a hand. The dealer changes with every
    hand, which is how a new one is told."""
    event: Event
    match move:
        case PlaceBid():
            event = BidPlaced(actor=move.actor, tricks=move.tricks, blind=move.blind)
        case LookAtHand():
            event = HandSeen(actor=move.actor)
        case PlayCard():
            event = CardPlayed(actor=move.actor, card=move.card)
    if after.hand is None or (before.hand and before.hand.dealer == after.hand.dealer):
        return (event,)
    return (event, hand_dealt_event(after.hand))


def move_for_event(event: Event) -> Move | None:
    """The move ``event`` records, or ``None`` for a deal."""
    match event:
        case BidPlaced():
            return PlaceBid(actor=event.actor, tricks=event.tricks, blind=event.blind)
        case HandSeen():
            return LookAtHand(actor=event.actor)
        case CardPlayed():
            return PlayCard(actor=event.actor, card=event.card)
        case HandDealt():
            return None


def dealt_order(event: Event) -> list[Card] | None:
    """The shuffled deck as ``game._deal_hand`` sliced it: each seat's cards, in ``Seat`` order.
    ``None`` if ``event`` is not a deal."""
    if not isinstance(event, HandDealt):
        return None
    by_seat = dict(event.hands)
    return [card for seat in Seat for card in by_seat[seat]]
