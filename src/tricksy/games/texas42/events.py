"""Immutable events appended to the game log (DESIGN.md §4.1), and the way from a move to its events
and back.

Event shapes are the persistence contract: ``storage`` serializes these to ``EVENT#<seq>`` items
and replays them to rebuild state, so changing a field here is a data migration.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from .dominoes import Domino
from .house_rules import STANDARD_CONTRACT
from .moves import ConfirmBid, DeclareContract, Move, Pass, PlaceBid, PlayDomino
from .state import GameState, HandState, PlayerId, Seat
from .suits import Suit, Trump


@dataclass(frozen=True, slots=True)
class HandDealt:
    """Records the deal so a hand can be replayed exactly."""

    hands: tuple[tuple[Seat, tuple[Domino, ...]], ...]
    dealer: Seat
    type: Literal["HAND_DEALT"] = "HAND_DEALT"


@dataclass(frozen=True, slots=True)
class BidPlaced:
    actor: PlayerId
    contract: str | None = None
    points: int | None = None
    marks: int | None = None
    type: Literal["BID"] = "BID"


@dataclass(frozen=True, slots=True)
class Passed:
    actor: PlayerId
    type: Literal["PASS"] = "PASS"


@dataclass(frozen=True, slots=True)
class BidConfirmed:
    """Public accept/decline of a pending bid (plunge). Logged unconditionally, never suppressed
    on decline - that a plunge was proposed and how the partner answered is table information."""

    actor: PlayerId
    accept: bool
    type: Literal["BID_CONFIRMED"] = "BID_CONFIRMED"


@dataclass(frozen=True, slots=True)
class ContractDeclared:
    actor: PlayerId
    contract: str
    trump: Trump = None
    type: Literal["CONTRACT_DECLARED"] = "CONTRACT_DECLARED"


@dataclass(frozen=True, slots=True)
class DominoPlayed:
    """Must carry ``declared_suit`` (DESIGN.md §5.2): once a declaration is possible, the led
    suit is a decision, not a function of the tile, so a log without it cannot be replayed."""

    actor: PlayerId
    domino: Domino
    declared_suit: Suit | None = None
    type: Literal["PLAY_DOMINO"] = "PLAY_DOMINO"


type Event = HandDealt | BidPlaced | Passed | BidConfirmed | ContractDeclared | DominoPlayed


def event_for_move(state: GameState, move: Move) -> Event:
    """The event ``move`` produces, given the state it was applied to. ``state`` is only needed
    for ``DeclareContract``, which may leave its contract unsaid when the bidding settled it."""
    if isinstance(move, PlaceBid):
        return BidPlaced(
            actor=move.actor, contract=move.contract, points=move.points, marks=move.marks
        )
    if isinstance(move, Pass):
        return Passed(actor=move.actor)
    if isinstance(move, ConfirmBid):
        return BidConfirmed(actor=move.actor, accept=move.accept)
    if isinstance(move, DeclareContract):
        hand = state.hand
        assert hand is not None
        contract = move.contract or hand.contract or STANDARD_CONTRACT
        return ContractDeclared(actor=move.actor, contract=contract, trump=move.trump)
    if isinstance(move, PlayDomino):
        return DominoPlayed(actor=move.actor, domino=move.domino, declared_suit=move.declared_suit)
    raise TypeError(f"unknown move type: {move!r}")


def hand_dealt_event(hand: HandState) -> HandDealt:
    return HandDealt(hands=tuple((seat, hand.hands[seat]) for seat in Seat), dealer=hand.dealer)


def events_for_move(
    state_before: GameState, move: Move, state_after: GameState
) -> tuple[Event, ...]:
    """``move``'s own event, plus a trailing ``HandDealt`` when it closed a hand and the game
    dealt straight into the next one - the automatic re-deal inside ``apply_move``'s
    ``_complete_hand`` that has no move of its own. Detected by the dealer changing: at
    ``GAME_OVER`` ``state_after.hand`` is ``None`` and nothing trails."""
    events: tuple[Event, ...] = (event_for_move(state_before, move),)
    dealer_before = state_before.hand.dealer if state_before.hand is not None else None
    hand_after = state_after.hand
    if hand_after is not None and hand_after.dealer != dealer_before:
        events += (hand_dealt_event(hand_after),)
    return events


def opening_event(state: GameState) -> HandDealt:
    """The deal a new game began with."""
    assert state.hand is not None
    return hand_dealt_event(state.hand)


def move_for_event(event: Event) -> Move | None:
    """The move ``event`` records, or ``None`` for a deal."""
    if isinstance(event, BidPlaced):
        return PlaceBid(
            actor=event.actor, contract=event.contract, points=event.points, marks=event.marks
        )
    if isinstance(event, Passed):
        return Pass(actor=event.actor)
    if isinstance(event, BidConfirmed):
        return ConfirmBid(actor=event.actor, accept=event.accept)
    if isinstance(event, ContractDeclared):
        return DeclareContract(actor=event.actor, contract=event.contract, trump=event.trump)
    if isinstance(event, DominoPlayed):
        return PlayDomino(actor=event.actor, domino=event.domino, declared_suit=event.declared_suit)
    return None


def dealt_order(event: Event) -> list[Domino] | None:
    """The shuffled set as ``game._deal_hand`` sliced it: each seat's tiles, in ``Seat`` order.
    ``None`` if ``event`` is not a deal."""
    if not isinstance(event, HandDealt):
        return None
    by_seat = dict(event.hands)
    return [domino for seat in Seat for domino in by_seat[seat]]
