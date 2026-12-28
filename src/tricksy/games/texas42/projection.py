"""Player-specific views (DESIGN.md §4.2). The one place hidden-information rules live
(invariant 5): every client type consumes this output, so it must strip other players' hands and
stay plain JSON-able data with nothing CLI-specific (DESIGN.md §11).

``GameState`` turns out to hide very little - the auction, tricks, marks, declarer and contract
are all things every seat already knows at a real table. The only genuine secret is
``HandState.hands`` for every seat other than the caller, so ``project()`` is mostly the public
parts of ``state`` copied to plain data, with the caller's own hand substituted for the full
``hands`` mapping and ``legal_moves`` filled in when it's their turn.

The small encoders below deliberately don't share code with :mod:`tricksy.storage.codec`: invariant
1 forbids ``tricksy.games.texas42`` importing from ``tricksy.storage``, and the two modules serve
different purposes anyway - ``codec`` is a durable DynamoDB wire format, this is a read-model for
clients.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from .bidding import highest_bid
from .contracts import get as get_contract
from .dominoes import Domino
from .errors import GameNotOver
from .events import Event
from .game import legal_moves as _legal_moves
from .moves import ConfirmBid, DeclareContract, Move, Pass, PlaceBid, PlayDomino
from .review import reviewed_hands
from .scoring import needed_to_set
from .state import (
    Bid,
    FinishedHand,
    GameState,
    PendingBid,
    Phase,
    PlayerId,
    Seat,
    Team,
    Trick,
    other_team,
    seat_of,
    team_of,
)


def _encode_domino(domino: Domino) -> str:
    return str(domino)


def _encode_trick(trick: Trick) -> dict[str, Any]:
    return {
        "plays": [
            {"seat": play.seat.value, "domino": _encode_domino(play.domino)} for play in trick.plays
        ],
        "declared_suit": trick.declared_suit.value if trick.declared_suit is not None else None,
        "winner": trick.winner.value if trick.winner is not None else None,
        "points": trick.points if trick.winner is not None else None,
    }


def _encode_bid(bid: Bid) -> dict[str, Any]:
    """One auction entry. A pass has neither ``points`` nor ``marks``, as on ``Bid`` itself."""
    return {
        "seat": bid.bidder.value,
        "contract": bid.contract,
        "points": bid.points,
        "marks": bid.marks,
    }


def _encode_pending_bid(pending: PendingBid) -> dict[str, Any]:
    return {"seat": pending.bidder.value, "contract": pending.contract, "marks": pending.marks}


def _encode_by_side(amounts: Mapping[Team, int]) -> dict[str, int]:
    return {
        "north_south": amounts.get(Team.NORTH_SOUTH, 0),
        "east_west": amounts.get(Team.EAST_WEST, 0),
    }


def _encode_points_needed(
    bid: Bid | None, declarer: Seat | None, contract: str | None
) -> dict[str, int] | None:
    """What each side must take to win the hand, once there is a contract that is won on points."""
    if bid is None or declarer is None or contract is None:
        return None
    needed = get_contract(contract).points_needed(bid)
    if needed is None:
        return None
    declaring = team_of(declarer)
    return _encode_by_side({declaring: needed, other_team(declaring): needed_to_set(needed)})


def _encode_finished_hand(hand: FinishedHand) -> dict[str, Any]:
    """Under the names the same things have for the hand in progress."""
    high_bid = highest_bid(hand.bids)
    return {
        "dealer": hand.dealer.value,
        "bids": [_encode_bid(bid) for bid in hand.bids],
        "high_bid": _encode_bid(high_bid) if high_bid is not None else None,
        "declarer": hand.declarer.value,
        "contract": hand.contract,
        "points_needed": _encode_points_needed(high_bid, hand.declarer, hand.contract),
        "trump": hand.trump.value if hand.trump is not None else None,
        "completed_tricks": [_encode_trick(trick) for trick in hand.tricks],
        "marks_won": _encode_by_side(hand.marks_won),
    }


def _encode_move(move: Move) -> dict[str, Any]:
    if isinstance(move, PlaceBid):
        return {
            "kind": move.kind,
            "contract": move.contract,
            "points": move.points,
            "marks": move.marks,
        }
    if isinstance(move, Pass):
        return {"kind": move.kind}
    if isinstance(move, ConfirmBid):
        return {"kind": move.kind, "accept": move.accept}
    if isinstance(move, DeclareContract):
        return {
            "kind": move.kind,
            "contract": move.contract,
            "trump": move.trump.value if move.trump is not None else None,
        }
    if isinstance(move, PlayDomino):
        return {
            "kind": move.kind,
            "domino": _encode_domino(move.domino),
            "declared_suit": (move.declared_suit.value if move.declared_suit is not None else None),
        }
    raise TypeError(f"unknown move type: {move!r}")


def project(state: GameState, player_id: PlayerId) -> dict[str, Any]:
    """Render ``state`` as the view ``player_id`` is allowed to see.

    Includes their own hand, the auction, the current trick, trump, scores, whose turn it is, and
    their legal moves when it is their turn. ``high_bid`` is the bid winning the auction so far and,
    once play starts, the one the declarer has to make; it is stated rather than left to clients
    because ranking bids is a rule. ``pending_bid`` is a proposal awaiting its bidder's partner,
    which is not in ``bids`` until accepted; ``declined_bids`` are the ones that were refused.
    ``points_needed`` is what each side must take to win the hand, and each finished trick says what
    it was worth; it is ``None`` until there is a contract, and for one not won on points.
    ``last_hand`` is the hand before this one, all of it played face up.

    Raises ``KeyError`` if ``player_id`` is not seated in this game, the same convention
    :func:`tricksy.games.texas42.state.seat_of` uses elsewhere in the engine.
    """
    seat = seat_of(state, player_id)
    hand = state.hand
    high_bid = highest_bid(hand.bids) if hand is not None else None

    return {
        "game_id": state.game_id,
        "phase": state.phase.value,
        "seat": seat.value,
        "dealer": hand.dealer.value if hand is not None else None,
        "to_act": state.to_act.value if state.to_act is not None else None,
        "marks": _encode_by_side(state.marks),
        "bids": [_encode_bid(bid) for bid in hand.bids] if hand is not None else [],
        "high_bid": _encode_bid(high_bid) if high_bid is not None else None,
        "pending_bid": (
            _encode_pending_bid(hand.pending_bid)
            if hand is not None and hand.pending_bid is not None
            else None
        ),
        "declined_bids": (
            [_encode_pending_bid(declined) for declined in hand.declined_bids]
            if hand is not None
            else []
        ),
        "declarer": (
            hand.declarer.value if hand is not None and hand.declarer is not None else None
        ),
        "contract": hand.contract if hand is not None else None,
        "points_needed": (
            _encode_points_needed(high_bid, hand.declarer, hand.contract)
            if hand is not None
            else None
        ),
        "trump": hand.trump.value if hand is not None and hand.trump is not None else None,
        "hand": (
            [_encode_domino(domino) for domino in hand.hands[seat]] if hand is not None else None
        ),
        "current_trick": _encode_trick(hand.current_trick) if hand is not None else None,
        "completed_tricks": (
            [_encode_trick(trick) for trick in hand.completed_tricks] if hand is not None else []
        ),
        "last_hand": (
            _encode_finished_hand(state.last_hand) if state.last_hand is not None else None
        ),
        "legal_moves": [_encode_move(move) for move in _legal_moves(state, player_id)],
    }


def review(state: GameState, player_id: PlayerId, events: Sequence[Event]) -> list[dict[str, Any]]:
    """Every hand of a finished game, for a player who was in it to look back through. ``events`` is
    the game's whole log.

    This is the only thing that shows anybody another player's hand, so it checks for itself that
    there is nothing left to spoil: it raises :class:`~tricksy.games.texas42.errors.GameNotOver`
    before ``GAME_OVER``, and ``KeyError`` for somebody not seated, as :func:`project` does.

    A hand has what ``last_hand`` has, and ``hands``, the seven tiles dealt to each seat in order;
    ``marks``, each side's total before it was played; and ``declined_bids``.
    """
    seat_of(state, player_id)
    if state.phase is not Phase.GAME_OVER:
        raise GameNotOver(f"game {state.game_id!r} is not finished")
    marks = dict.fromkeys(Team, 0)
    hands = []
    for reviewed in reviewed_hands(state, events):
        hands.append(
            {
                **_encode_finished_hand(reviewed.hand),
                "declined_bids": [_encode_bid(bid) for bid in reviewed.declined_bids],
                "hands": [[_encode_domino(tile) for tile in reviewed.dealt[seat]] for seat in Seat],
                "marks": _encode_by_side(marks),
            }
        )
        for team, won in reviewed.hand.marks_won.items():
            marks[team] += won
    return hands
