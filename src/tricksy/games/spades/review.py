"""Puts a finished game back together from its log, hand by hand, to be looked through afterwards.

This reads the log as a record of what happened and never asks whether a move was legal, so a game
stays readable after a rule is corrected. What comes out holds every seat's cards: only
:func:`tricksy.games.spades.projection.review` may show it to anybody.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace

from .cards import Card
from .events import BidPlaced, CardPlayed, Event, HandDealt
from .scoring import add_result, score_hand
from .state import Bid, FinishedHand, GameState, PlayedCard, Score, Seat, Team, Trick
from .tricks import trick_winner


@dataclass(frozen=True, slots=True)
class ReviewedHand:
    #: Everybody's thirteen cards, as dealt.
    dealt: Mapping[Seat, tuple[Card, ...]]
    #: The score before it was played.
    scores: Mapping[Team, Score]
    hand: FinishedHand


def reviewed_hands(state: GameState, events: Sequence[Event]) -> tuple[ReviewedHand, ...]:
    """Every hand in ``events``, the whole log of the finished game ``state``."""
    seats = {player_id: seat for seat, player_id in state.players.items()}
    starts = [i for i, event in enumerate(events) if isinstance(event, HandDealt)]
    scores: Mapping[Team, Score] = dict.fromkeys(Team, Score())
    hands = []
    for start, end in zip(starts, [*starts[1:], len(events)], strict=True):
        deal, moves = events[start], events[start + 1 : end]
        assert isinstance(deal, HandDealt)
        bids = tuple(
            Bid(seats[e.actor], e.tricks, e.blind) for e in moves if isinstance(e, BidPlaced)
        )
        plays = [PlayedCard(seats[e.actor], e.card) for e in moves if isinstance(e, CardPlayed)]
        tricks = tuple(
            replace(trick, winner=trick_winner(trick, state.config.deck))
            for trick in (
                Trick(tuple(plays[i : i + len(Seat)])) for i in range(0, len(plays), len(Seat))
            )
        )
        results = score_hand(bids, tricks, scores, state.config)
        hands.append(
            ReviewedHand(dict(deal.hands), scores, FinishedHand(deal.dealer, bids, tricks, results))
        )
        scores = {team: add_result(scores[team], results[team], state.config) for team in Team}
    return tuple(hands)
