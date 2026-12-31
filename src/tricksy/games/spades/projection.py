"""Player-specific views (DESIGN.md §4.2): the one place that decides what a player of spades may
see (invariant 5). The secrets are what the other three hold, and a player's own hand for as long as
they may bid blind nil.

Everything here is plain JSON-able data. The encoders are deliberately not shared with storage,
whose format has to last.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from tricksy.games.errors import GameNotOver
from tricksy.games.ids import PlayerId

from .events import Event
from .game import is_hand_hidden, legal_moves
from .moves import LookAtHand, Move, PlaceBid, PlayCard
from .review import reviewed_hands
from .state import (
    Bid,
    FinishedHand,
    GameState,
    HandResult,
    Phase,
    Score,
    Seat,
    Team,
    Trick,
    seat_of,
)
from .tricks import spades_broken


def _encode_bid(bid: Bid) -> dict[str, Any]:
    return {"seat": bid.bidder.value, "tricks": bid.tricks, "blind": bid.blind}


def _encode_trick(trick: Trick) -> dict[str, Any]:
    return {
        "plays": [{"seat": play.seat.value, "card": str(play.card)} for play in trick.plays],
        "winner": trick.winner.value if trick.winner is not None else None,
    }


def _encode_scores(scores: Mapping[Team, Score]) -> dict[str, Any]:
    return {
        team.name.lower(): {"points": scores[team].points, "bags": scores[team].bags}
        for team in Team
    }


def _encode_result(result: HandResult) -> dict[str, int]:
    return {
        "bid_points": result.bid_points,
        "nil_points": result.nil_points,
        "bags": result.bags,
        "penalty": result.penalty,
        "points": result.points,
    }


def _encode_finished_hand(hand: FinishedHand) -> dict[str, Any]:
    """Under the names the same things have for the hand in progress."""
    return {
        "dealer": hand.dealer.value,
        "bids": [_encode_bid(bid) for bid in hand.bids],
        "completed_tricks": [_encode_trick(trick) for trick in hand.tricks],
        "results": {team.name.lower(): _encode_result(hand.results[team]) for team in Team},
    }


def _encode_move(move: Move) -> dict[str, Any]:
    match move:
        case PlaceBid():
            return {"kind": move.kind, "tricks": move.tricks, "blind": move.blind}
        case LookAtHand():
            return {"kind": move.kind}
        case PlayCard():
            return {"kind": move.kind, "card": str(move.card)}


def project(state: GameState, player_id: PlayerId) -> dict[str, Any]:
    """Render ``state`` as the view ``player_id`` is allowed to see.

    ``bids`` are in the order they were made. ``scores`` has each side's points, and its bags since
    the last penalty. ``last_hand`` is the hand before this one, all of it played face up, with what
    it did to each side's score. ``hand`` is ``None`` between hands and also while the player may
    not see it, which ``hand_is_hidden`` tells apart.

    Raises ``KeyError`` if ``player_id`` is not seated in this game.
    """
    seat = seat_of(state, player_id)
    hand = state.hand
    is_hidden = is_hand_hidden(state, seat)
    return {
        "game_id": state.game_id,
        "phase": state.phase.value,
        "seat": seat.value,
        "dealer": hand.dealer.value if hand is not None else None,
        "to_act": state.to_act.value if state.to_act is not None else None,
        "scores": _encode_scores(state.scores),
        "bids": [_encode_bid(bid) for bid in hand.bids] if hand is not None else [],
        "hand": (
            [str(card) for card in hand.hands[seat]] if hand is not None and not is_hidden else None
        ),
        "hand_is_hidden": is_hidden,
        "spades_broken": hand is not None and spades_broken(hand, state.config.deck),
        "current_trick": _encode_trick(hand.current_trick) if hand is not None else None,
        "completed_tricks": (
            [_encode_trick(trick) for trick in hand.completed_tricks] if hand is not None else []
        ),
        "last_hand": (
            _encode_finished_hand(state.last_hand) if state.last_hand is not None else None
        ),
        "legal_moves": [_encode_move(move) for move in legal_moves(state, player_id)],
    }


def review(state: GameState, events: Sequence[Event]) -> list[dict[str, Any]]:
    """Every hand of a finished game, for anybody to look back through. ``events`` is its whole log.

    This is the only thing that shows anybody another player's hand, so it checks for itself that
    there is nothing left to spoil: it raises :class:`~tricksy.games.errors.GameNotOver` before
    ``GAME_OVER``.

    A hand has what ``last_hand`` has, and ``hands``, the thirteen cards dealt to each seat in
    order, and ``scores``, as they stood before it was played.
    """
    if state.phase is not Phase.GAME_OVER:
        raise GameNotOver(f"game {state.game_id!r} is not finished")
    return [
        {
            **_encode_finished_hand(reviewed.hand),
            "hands": [[str(card) for card in reviewed.dealt[seat]] for seat in Seat],
            "scores": _encode_scores(reviewed.scores),
        }
        for reviewed in reviewed_hands(state, events)
    ]
