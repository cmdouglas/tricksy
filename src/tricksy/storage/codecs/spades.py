"""Codec between the dataclasses of spades and plain DynamoDB attribute maps (DESIGN.md §4.1).

Engine dataclasses are the wire format's source of truth: adding a field there is a data migration,
and this module is where the default for older items would go.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from tricksy.games.spades.cards import Card, parse
from tricksy.games.spades.events import BidPlaced, CardPlayed, Event, HandDealt, HandSeen
from tricksy.games.spades.house_rules import HouseRules
from tricksy.games.spades.state import (
    Bid,
    FinishedHand,
    GameState,
    HandResult,
    HandState,
    Phase,
    PlayedCard,
    Score,
    Seat,
    Team,
    Trick,
)

from .base import AttributeMap


def _encode_cards(cards: tuple[Card, ...]) -> list[str]:
    return [str(card) for card in cards]


def _decode_cards(data: list[str]) -> tuple[Card, ...]:
    return tuple(parse(card) for card in data)


def _encode_bid(bid: Bid) -> AttributeMap:
    return {"bidder": bid.bidder.value, "tricks": bid.tricks, "blind": bid.blind}


def _decode_bid(data: Mapping[str, Any]) -> Bid:
    return Bid(Seat(data["bidder"]), data["tricks"], blind=data.get("blind", False))


def _encode_trick(trick: Trick) -> AttributeMap:
    return {
        "plays": [{"seat": play.seat.value, "card": str(play.card)} for play in trick.plays],
        "winner": trick.winner.value if trick.winner is not None else None,
    }


def _decode_trick(data: Mapping[str, Any]) -> Trick:
    winner = data["winner"]
    return Trick(
        plays=tuple(PlayedCard(Seat(play["seat"]), parse(play["card"])) for play in data["plays"]),
        winner=Seat(winner) if winner is not None else None,
    )


def _encode_hand_state(hand: HandState) -> AttributeMap:
    return {
        "dealer": hand.dealer.value,
        "hands": {str(seat.value): _encode_cards(cards) for seat, cards in hand.hands.items()},
        "bids": [_encode_bid(bid) for bid in hand.bids],
        "completed_tricks": [_encode_trick(trick) for trick in hand.completed_tricks],
        "current_trick": _encode_trick(hand.current_trick),
        "has_looked": hand.has_looked,
    }


def _decode_hand_state(data: Mapping[str, Any]) -> HandState:
    return HandState(
        dealer=Seat(data["dealer"]),
        hands={Seat(int(key)): _decode_cards(cards) for key, cards in data["hands"].items()},
        bids=tuple(_decode_bid(bid) for bid in data["bids"]),
        completed_tricks=tuple(_decode_trick(trick) for trick in data["completed_tricks"]),
        current_trick=_decode_trick(data["current_trick"]),
        has_looked=data.get("has_looked", False),
    )


def _encode_result(result: HandResult) -> AttributeMap:
    return {
        "bid_points": result.bid_points,
        "nil_points": result.nil_points,
        "bags": result.bags,
        "penalty": result.penalty,
    }


def _decode_result(data: Mapping[str, Any]) -> HandResult:
    return HandResult(
        bid_points=data["bid_points"],
        nil_points=data["nil_points"],
        bags=data["bags"],
        penalty=data["penalty"],
    )


def _encode_finished_hand(hand: FinishedHand) -> AttributeMap:
    return {
        "dealer": hand.dealer.value,
        "bids": [_encode_bid(bid) for bid in hand.bids],
        "tricks": [_encode_trick(trick) for trick in hand.tricks],
        "results": {str(team.value): _encode_result(r) for team, r in hand.results.items()},
    }


def _decode_finished_hand(data: Mapping[str, Any]) -> FinishedHand:
    return FinishedHand(
        dealer=Seat(data["dealer"]),
        bids=tuple(_decode_bid(bid) for bid in data["bids"]),
        tricks=tuple(_decode_trick(trick) for trick in data["tricks"]),
        results={Team(int(key)): _decode_result(r) for key, r in data["results"].items()},
    )


def encode_house_rules(rules: HouseRules) -> AttributeMap:
    return {
        "points_to_win": rules.points_to_win,
        "nil": rules.nil,
        "bags_per_penalty": rules.bags_per_penalty,
        "bag_penalty": rules.bag_penalty,
        "losing_score": rules.losing_score,
        "deck": rules.deck,
        "lowest_club_leads": rules.lowest_club_leads,
        "blind_nil_behind": rules.blind_nil_behind,
    }


def decode_house_rules(data: Mapping[str, Any]) -> HouseRules:
    return HouseRules(
        points_to_win=data["points_to_win"],
        nil=data["nil"],
        bags_per_penalty=data["bags_per_penalty"],
        bag_penalty=data["bag_penalty"],
        losing_score=data["losing_score"],
        deck=data["deck"],
        lowest_club_leads=data.get("lowest_club_leads", False),
        blind_nil_behind=data.get("blind_nil_behind"),
    )


def encode_game_state(state: GameState) -> AttributeMap:
    return {
        "game_id": state.game_id,
        "config": encode_house_rules(state.config),
        "players": {str(seat.value): player_id for seat, player_id in state.players.items()},
        "phase": state.phase.value,
        "scores": {
            str(team.value): {"points": score.points, "bags": score.bags}
            for team, score in state.scores.items()
        },
        "hand": _encode_hand_state(state.hand) if state.hand is not None else None,
        "to_act": state.to_act.value if state.to_act is not None else None,
        "last_hand": (
            _encode_finished_hand(state.last_hand) if state.last_hand is not None else None
        ),
    }


def decode_game_state(data: Mapping[str, Any]) -> GameState:
    hand, to_act, last_hand = data["hand"], data["to_act"], data["last_hand"]
    return GameState(
        game_id=data["game_id"],
        config=decode_house_rules(data["config"]),
        players={Seat(int(key)): value for key, value in data["players"].items()},
        phase=Phase(data["phase"]),
        scores={
            Team(int(key)): Score(points=score["points"], bags=score["bags"])
            for key, score in data["scores"].items()
        },
        hand=_decode_hand_state(hand) if hand is not None else None,
        to_act=Seat(to_act) if to_act is not None else None,
        last_hand=_decode_finished_hand(last_hand) if last_hand is not None else None,
    )


def encode_event(event: Event) -> AttributeMap:
    match event:
        case HandDealt():
            return {
                "type": event.type,
                "hands": [[seat.value, _encode_cards(cards)] for seat, cards in event.hands],
                "dealer": event.dealer.value,
            }
        case BidPlaced():
            return {
                "type": event.type,
                "actor": event.actor,
                "tricks": event.tricks,
                "blind": event.blind,
            }
        case HandSeen():
            return {"type": event.type, "actor": event.actor}
        case CardPlayed():
            return {"type": event.type, "actor": event.actor, "card": str(event.card)}


def decode_event(data: Mapping[str, Any]) -> Event:
    match data["type"]:
        case "HAND_DEALT":
            return HandDealt(
                hands=tuple((Seat(seat), _decode_cards(cards)) for seat, cards in data["hands"]),
                dealer=Seat(data["dealer"]),
            )
        case "BID":
            return BidPlaced(data["actor"], data["tricks"], blind=data.get("blind", False))
        case "LOOK":
            return HandSeen(actor=data["actor"])
        case "PLAY_CARD":
            return CardPlayed(actor=data["actor"], card=parse(data["card"]))
        case unknown:
            raise ValueError(f"unknown event type: {unknown!r}")
