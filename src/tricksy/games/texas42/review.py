"""Puts a finished game back together from its log, hand by hand, to be looked through afterwards.

This reads the log as a record of what happened and never asks whether a move was legal, so a game
stays readable after a rule is corrected. ``tricksy.storage.replay`` does the opposite: it plays the
moves again through the engine, and would refuse one that is no longer allowed.

What comes out holds every seat's tiles. Only
:func:`tricksy.games.texas42.projection.review` may show it to anybody.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, replace

from .bidding import highest_bid
from .contracts import get as get_contract
from .dominoes import Domino
from .events import (
    BidConfirmed,
    BidPlaced,
    ContractDeclared,
    DominoPlayed,
    Event,
    HandDealt,
    Passed,
)
from .house_rules import STANDARD_CONTRACT
from .state import Bid, FinishedHand, GameState, HandState, PlayedDomino, Seat, Trick


@dataclass(frozen=True, slots=True)
class ReviewedHand:
    """A finished hand, with what was not public while it was played."""

    #: Everybody's seven tiles, as dealt.
    dealt: Mapping[Seat, tuple[Domino, ...]]
    declined_bids: tuple[Bid, ...]
    hand: FinishedHand


def reviewed_hands(state: GameState, events: Sequence[Event]) -> tuple[ReviewedHand, ...]:
    """Every hand in ``events``, the whole log of the finished game ``state``."""
    return tuple(_review(state, deal, moves) for deal, moves in _split(events))


def _split(events: Sequence[Event]) -> Iterator[tuple[HandDealt, Sequence[Event]]]:
    starts = [i for i, event in enumerate(events) if isinstance(event, HandDealt)]
    for start, end in zip(starts, [*starts[1:], len(events)], strict=True):
        deal = events[start]
        assert isinstance(deal, HandDealt)
        yield deal, events[start + 1 : end]


def _review(state: GameState, deal: HandDealt, moves: Sequence[Event]) -> ReviewedHand:
    seats = {player_id: seat for seat, player_id in state.players.items()}
    bids: list[Bid] = []
    declined: list[Bid] = []
    plays: list[tuple[PlayedDomino, DominoPlayed]] = []
    named: str | None = None
    trump = None
    for event in moves:
        if isinstance(event, BidPlaced):
            bids.append(Bid(seats[event.actor], event.contract, event.points, event.marks))
        elif isinstance(event, Passed):
            bids.append(Bid(seats[event.actor]))
        elif isinstance(event, BidConfirmed):
            # The bid it answers was logged when it was proposed, and is a bid only if accepted.
            if not event.accept:
                declined.append(bids.pop())
        elif isinstance(event, ContractDeclared):
            # Splash is declared twice: by the bidder, and then with its trump by their partner.
            named, trump = event.contract, event.trump
        elif isinstance(event, DominoPlayed):
            plays.append((PlayedDomino(seats[event.actor], event.domino), event))

    winning = highest_bid(tuple(bids))
    assert winning is not None, "a finished hand was bid for"
    name = named or winning.contract or STANDARD_CONTRACT
    contract = get_contract(name)
    hand = HandState(
        dealer=deal.dealer, bids=tuple(bids), declarer=winning.bidder, contract=name, trump=trump
    )
    size = len(Seat) - (contract.sits_out(replace(state, hand=hand)) is not None)

    tricks = []
    for start in range(0, len(plays), size):
        played = plays[start : start + size]
        trick = Trick(tuple(play for play, _ in played), declared_suit=played[0][1].declared_suit)
        tricks.append(replace(trick, winner=contract.trick_winner(trick, trump, state.config)))
    hand = replace(hand, completed_tricks=tuple(tricks))
    marks_won = contract.score_hand(replace(state, hand=hand))
    assert marks_won is not None, "every hand of a finished game was decided"
    return ReviewedHand(
        dealt=dict(deal.hands),
        declined_bids=tuple(declined),
        hand=FinishedHand(
            dealer=deal.dealer,
            bids=hand.bids,
            declarer=winning.bidder,
            contract=name,
            trump=trump,
            tricks=hand.completed_tricks,
            marks_won=marks_won,
        ),
    )
