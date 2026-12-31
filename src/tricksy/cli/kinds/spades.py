"""Spades in the terminal: its views, its commands and its house-rule flags."""

from __future__ import annotations

import argparse
from typing import Any, Final

from .base import NO_HAND, CannotSay, render_legal_moves, seat_name

_SIDES: Final = (("NS", "north_south"), ("EW", "east_west"))

#: The order to hold cards in, by printed suit and then rank. Which outranks which depends on the
#: deck, and is not for a client to say.
_SUITS: Final = "SHDC"
_RANKS: Final = "AKQJT98765432"
_JOKERS: Final = ("BJ", "LJ")
_ORDER: Final = (*_JOKERS, *(rank + suit for suit in _SUITS for rank in _RANKS))

#: In place of a hand its own player may not see yet.
_HIDDEN: Final = "(hidden: when it is your turn, look at it or bid blind-nil)"

_DECKS: Final = ("standard", "jokers", "jokers_and_deuces")

#: Each house rule that is a number: its flag, and what the flag is for.
_NUMBERS: Final = {
    "points_to_win": ("--points", "score that wins the game"),
    "bags_per_penalty": ("--bags", "how many bags bring a penalty"),
    "bag_penalty": ("--bag-penalty", "points the penalty costs, or 0 for none"),
    "losing_score": ("--losing-score", "score, such as -200, that loses the game at once"),
    "blind_nil_behind": ("--blind-nil", "allow blind nil to a side at least N points behind"),
}


def render_view(view: dict[str, Any]) -> str:
    scores = view["scores"]
    to_act = view["to_act"]
    moves = view["legal_moves"]
    if view["phase"] == "PLAYING":
        moves = sorted(moves, key=lambda move: _ORDER.index(move["card"]))  # as the hand is
    suffix = " (you)" if to_act is not None and to_act == view["seat"] else ""
    lines = [
        f"phase: {view['phase']}",
        f"dealer: {seat_name(view['dealer'])}",
        "score: "
        + " - ".join(
            f"{side} {scores[key]['points']} ({_count(scores[key]['bags'], 'bag')})"
            for side, key in _SIDES
        ),
        *_render_last_hand(view["last_hand"]),
        f"to_act: {seat_name(to_act)}{suffix}",
        "",
        "bids:",
        _render_bids(view),
        f"spades broken: {'yes' if view['spades_broken'] else 'no'}",
        "",
        f"hand: {_HIDDEN if view['hand_is_hidden'] else _render_hand(view['hand'])}",
        "",
        "current trick:",
        _render_trick(view["current_trick"]),
        f"completed tricks: {len(view['completed_tricks'])}",
        "",
        "legal moves:",
        render_legal_moves({**view, "legal_moves": moves}, move_command),
    ]
    return "\n".join(lines)


def render_house_rules(rules: dict[str, Any]) -> str:
    return ", ".join(f"{k}={'none' if v is None else v}" for k, v in rules.items())


def summarize_house_rules(rules: dict[str, Any]) -> str:
    return f"to {rules['points_to_win']}, deck={rules['deck']}"


def move_command(move: dict[str, Any], game_id: str) -> str:
    if move["kind"] == "BID":
        return f"tricksy bid {game_id} {_bid_label(move)}"
    if move["kind"] == "LOOK":
        return f"tricksy bid {game_id} look"
    if move["kind"] == "PLAY_CARD":
        return f"tricksy play {game_id} {move['card']}"
    raise ValueError(f"unknown move kind: {move['kind']!r}")


def parse_bid(token: str, contract: str | None) -> dict[str, Any]:
    named: dict[str, dict[str, Any]] = {
        "nil": {"kind": "BID", "tricks": 0},
        "blind-nil": {"kind": "BID", "tricks": 0, "blind": True},
        "look": {"kind": "LOOK"},
    }
    if contract is None and token.lower() in named:
        return named[token.lower()]
    if contract is None and token.isdecimal():
        return {"kind": "BID", "tricks": int(token)}
    raise CannotSay("expected a number of tricks, 'nil', 'blind-nil', or 'look' to see your hand")


def parse_declaration(what: dict[str, Any]) -> dict[str, Any]:
    raise CannotSay("there is nothing to declare in spades")


def parse_play(piece: str, declared_suit: int | None) -> dict[str, Any]:
    if declared_suit is not None:
        raise CannotSay("--declare is not for spades")
    return {"kind": "PLAY_CARD", "card": piece}


def add_house_rule_flags(parser: argparse.ArgumentParser) -> None:
    group = parser.add_argument_group("house rules for spades")
    for name, (flag, what) in _NUMBERS.items():
        group.add_argument(flag, type=int, dest=name, metavar="N", help=what)
    group.add_argument("--no-nil", action="store_true", help="the least anybody may bid is 1")
    group.add_argument("--deck", choices=_DECKS)
    group.add_argument(
        "--lowest-club-leads",
        action="store_true",
        help="whoever holds the lowest club leads it to the first trick",
    )


def house_rules_body(args: argparse.Namespace) -> dict[str, Any]:
    body = {name: getattr(args, name) for name in (*_NUMBERS, "deck")}
    given = {name: value for name, value in body.items() if value is not None}
    if args.no_nil:
        given["nil"] = False
    if args.lowest_club_leads:
        given["lowest_club_leads"] = True
    return given


def _count(number: int, noun: str) -> str:
    return f"{number} {noun}" if number == 1 else f"{number} {noun}s"


def _bid_label(bid: dict[str, Any]) -> str:
    if bid["blind"]:
        return "blind-nil"
    return "nil" if bid["tricks"] == 0 else str(bid["tricks"])


def _taken_by(tricks: list[dict[str, Any]], seats: tuple[int, ...]) -> int:
    return sum(trick["winner"] in seats for trick in tricks)


def _render_bids(view: dict[str, Any]) -> str:
    """Each with what its bidder has taken so far, once there are tricks to take."""
    if not view["bids"]:
        return "  (no bids yet)"
    lines = []
    for bid in view["bids"]:
        taken = _taken_by(view["completed_tricks"], (bid["seat"],))
        suffix = f", taken {taken}" if view["phase"] == "PLAYING" else ""
        lines.append(f"  {seat_name(bid['seat'])}: {_bid_label(bid)}{suffix}")
    return "\n".join(lines)


def _render_last_hand(hand: dict[str, Any] | None) -> list[str]:
    """A line for each side: what it bid and took, and what that did to its score."""
    if hand is None:
        return []
    lines = []
    for index, (side, key) in enumerate(_SIDES):
        seats = (index, index + 2)
        bids = "+".join(_bid_label(bid) for bid in hand["bids"] if bid["seat"] in seats)
        result = hand["results"][key]
        parts = [
            f"{name} {result[part]:+}"
            for name, part in (
                ("bid", "bid_points"),
                ("nil", "nil_points"),
                ("bags", "bags"),
                ("penalty", "penalty"),
            )
            if result[part]
        ]
        why = f" ({', '.join(parts)})" if len(parts) > 1 else ""
        taken = _taken_by(hand["completed_tricks"], seats)
        lines.append(f"last hand: {side} bid {bids}, took {taken}: {result['points']:+}{why}")
    return lines


def _render_hand(hand: list[str] | None) -> str:
    """Sorted, with a wider gap between suits: thirteen cards are hard to read as dealt."""
    if not hand:
        return NO_HAND
    suits: dict[str, list[str]] = {suit: [] for suit in _SUITS}
    for card in hand:
        suits["S" if card in _JOKERS else card[1]].append(card)
    return "   ".join(" ".join(sorted(held, key=_ORDER.index)) for held in suits.values() if held)


def _render_trick(trick: dict[str, Any] | None) -> str:
    if trick is None:
        return "  (no hand in progress)"
    if not trick["plays"]:
        return "  (no plays yet)"
    return "\n".join(f"  {seat_name(play['seat'])}: {play['card']}" for play in trick["plays"])
