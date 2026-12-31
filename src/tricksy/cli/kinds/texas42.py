"""Texas 42 in the terminal: its views, its commands and its house-rule flags."""

from __future__ import annotations

import argparse
import re
from typing import Any, Final

from .base import NO_HAND, CannotSay, render_legal_moves, seat_name

_SUIT_NAMES: Final = ("blanks", "aces", "deuces", "treys", "fours", "fives", "sixes", "doubles")

_MARKS_RE: Final = re.compile(r"^(\d+)-marks?$")

_BIDS: Final = (
    "expected a points bid (30-42), 'pass', 'N-marks' (optionally with --contract), 'confirm', "
    "or 'decline'"
)

_DECLARED_LEAD_CHOICES: Final = ("never", "first_trick", "always")


def render_view(view: dict[str, Any]) -> str:
    marks = view["marks"]
    to_act = view["to_act"]
    suffix = " (you)" if to_act is not None and to_act == view["seat"] else ""
    contract = view["contract"] if view["contract"] is not None else "-"
    # A null trump means "no trump" only once play starts; before that it is simply not named yet.
    trump = _trump_label(view["trump"]) if view["phase"] == "PLAYING" else _suit_name(view["trump"])
    high_bid = view["high_bid"]
    high_bid_label = (
        "-" if high_bid is None else f"{_bid_label(high_bid)} ({seat_name(high_bid['seat'])})"
    )

    lines = [
        f"phase: {view['phase']}",
        f"dealer: {seat_name(view['dealer'])}",
        f"marks: NS {marks['north_south']} - EW {marks['east_west']}",
        *_render_last_hand(view.get("last_hand")),
        f"declarer: {seat_name(view['declarer'])}  contract: {contract}  trump: {trump}",
        f"high bid: {high_bid_label}",
        f"to_act: {seat_name(to_act)}{suffix}",
        "",
        "auction:",
        _render_auction(view),
        "",
        f"hand: {'  '.join(view['hand']) if view['hand'] else NO_HAND}",
        "",
        "current trick:",
        _render_trick(view["current_trick"]),
        f"completed tricks: {len(view['completed_tricks'])}",
        *_render_points(view),
        "",
        "legal moves:",
        render_legal_moves(view, move_command),
    ]
    return "\n".join(lines)


def render_house_rules(rules: dict[str, Any]) -> str:
    parts = [
        f"contracts={','.join(rules['enabled_contracts'])}",
        f"marks_to_win={rules['marks_to_win']}",
        f"doubles_are_own_suit={rules['doubles_are_own_suit']}",
        f"allow_declared_lead={rules['allow_declared_lead']}",
    ]
    for contract_name, options in sorted(rules.get("contract_options", {}).items()):
        for key, value in sorted(options.items()):
            parts.append(f"{contract_name}.{key}={value}")
    return ", ".join(parts)


def summarize_house_rules(rules: dict[str, Any]) -> str:
    return ",".join(rules["enabled_contracts"])


def move_command(move: dict[str, Any], game_id: str) -> str:
    kind = move["kind"]

    if kind == "BID":
        if move["points"] is not None:
            return f"tricksy bid {game_id} {move['points']}"
        marks = move["marks"]
        unit = "mark" if marks == 1 else "marks"
        contract_flag = f" --contract {move['contract']}" if move["contract"] is not None else ""
        return f"tricksy bid {game_id} {marks}-{unit}{contract_flag}"
    if kind == "PASS":
        return f"tricksy bid {game_id} pass"
    if kind == "CONFIRM_BID":
        return f"tricksy bid {game_id} {'confirm' if move['accept'] else 'decline'}"
    if kind == "DECLARE_CONTRACT":
        what = (
            f"trump={_suit_name(move['trump'])}" if move["trump"] is not None else move["contract"]
        )
        return f"tricksy declare {game_id} {what}"
    if kind == "PLAY_DOMINO":
        declare_flag = (
            f" --declare {_suit_name(move['declared_suit'])}"
            if move["declared_suit"] is not None
            else ""
        )
        return f"tricksy play {game_id} {move['domino']}{declare_flag}"
    raise ValueError(f"unknown move kind: {kind!r}")


def parse_bid(raw_token: str, contract: str | None) -> dict[str, Any]:
    token = raw_token.lower()

    if token in ("pass", "confirm", "decline"):
        if contract is not None:
            raise CannotSay(_BIDS)
        if token == "pass":
            return {"kind": "PASS"}
        return {"kind": "CONFIRM_BID", "accept": token == "confirm"}

    marks_match = _MARKS_RE.match(token)
    if marks_match is not None:
        body: dict[str, Any] = {"kind": "BID", "marks": int(marks_match.group(1))}
        if contract is not None:
            body["contract"] = contract
        return body

    if contract is None and token.isdecimal():
        return {"kind": "BID", "points": int(token)}
    raise CannotSay(_BIDS)


def parse_declaration(what: dict[str, Any]) -> dict[str, Any]:
    return {"kind": "DECLARE_CONTRACT", **what}


def parse_play(piece: str, declared_suit: int | None) -> dict[str, Any]:
    body: dict[str, Any] = {"kind": "PLAY_DOMINO", "domino": piece}
    if declared_suit is not None:
        body["declared_suit"] = declared_suit
    return body


def add_house_rule_flags(parser: argparse.ArgumentParser) -> None:
    group = parser.add_argument_group("house rules for texas42")
    group.add_argument("--contracts", default=None, help="comma-separated, e.g. nello,plunge")
    group.add_argument("--marks", type=int, default=None, dest="marks")
    group.add_argument("--doubles-trump", action="store_true", dest="doubles_trump")
    group.add_argument("--declared-leads", choices=_DECLARED_LEAD_CHOICES, default=None)
    group.add_argument(
        "--set",
        action="append",
        dest="set",
        type=_parse_set_option,
        metavar="CONTRACT.KEY=VALUE",
        default=None,
    )


def house_rules_body(args: argparse.Namespace) -> dict[str, Any]:
    body: dict[str, Any] = {}
    if args.contracts is not None:
        body["enabled_contracts"] = [c for c in args.contracts.split(",") if c]
    if args.marks is not None:
        body["marks_to_win"] = args.marks
    if args.doubles_trump:
        body["doubles_are_own_suit"] = True
    if args.declared_leads is not None:
        body["allow_declared_lead"] = args.declared_leads
    if args.set:
        options: dict[str, dict[str, Any]] = {}
        for contract, key, value in args.set:
            options.setdefault(contract, {})[key] = value
        body["contract_options"] = options
    return body


def _parse_set_option(raw: str) -> tuple[str, str, Any]:
    contract, dot, rest = raw.partition(".")
    key, eq, value = rest.partition("=")
    if not dot or not eq or not contract or not key:
        raise argparse.ArgumentTypeError(f"invalid --set {raw!r}, expected CONTRACT.KEY=VALUE")
    return contract, key, _coerce_option_value(value)


def _coerce_option_value(value: str) -> Any:
    if value == "true":
        return True
    if value == "false":
        return False
    try:
        return int(value)
    except ValueError:
        return value


def parse_suit(value: str) -> int:
    lowered = value.lower()
    if lowered in _SUIT_NAMES:
        return _SUIT_NAMES.index(lowered)
    if lowered.isdecimal() and int(lowered) < len(_SUIT_NAMES):
        return int(lowered)
    raise argparse.ArgumentTypeError(
        f"invalid suit {value!r}, expected 0-7 or {'/'.join(_SUIT_NAMES)}"
    )


def _suit_name(suit: int | None) -> str:
    return "-" if suit is None else _SUIT_NAMES[suit]


def _trump_label(trump: int | None) -> str:
    """Prose spelling, e.g. ``trump: no trump``."""
    return "no trump" if trump is None else _suit_name(trump)


def _bid_label(bid: dict[str, Any]) -> str:
    """``pass``, ``31``, or ``plunge, 4 marks``."""
    if bid["marks"] is not None:
        unit = "mark" if bid["marks"] == 1 else "marks"
        prefix = f"{bid['contract']}, " if bid["contract"] is not None else ""
        return f"{prefix}{bid['marks']} {unit}"
    return "pass" if bid["points"] is None else str(bid["points"])


def _render_auction(view: dict[str, Any]) -> str:
    declined = list(view.get("declined_bids", []))
    lines = []
    for bid in view["bids"]:
        # A refused bidder bids again on the same turn, so its refusals come just before its bid.
        lines += [_render_proposal(d, "declined") for d in declined if d["seat"] == bid["seat"]]
        declined = [d for d in declined if d["seat"] != bid["seat"]]
        lines.append(f"  {seat_name(bid['seat'])}: {_bid_label(bid)}")
    lines += [_render_proposal(d, "declined") for d in declined]
    pending = view["pending_bid"]
    if pending is not None:
        lines.append(
            _render_proposal(
                pending,
                f"proposed - waiting for {seat_name(view['to_act'])} to confirm or decline",
            )
        )
    return "\n".join(lines) if lines else "  (no bids yet)"


def _render_proposal(proposal: dict[str, Any], outcome: str) -> str:
    label = _bid_label({**proposal, "points": None})
    return f"  {seat_name(proposal['seat'])}: {label}  ({outcome})"


def _render_points(view: dict[str, Any]) -> list[str]:
    """``points: NS 13/30 - EW 2/13``: taken, and needed to win the hand. None if it is not won on
    points."""
    needed = view.get("points_needed")
    if needed is None:
        return []
    taken = [0, 0]
    for trick in view["completed_tricks"]:
        taken[trick["winner"] % 2] += trick["points"]
    return [f"points: NS {taken[0]}/{needed['north_south']} - EW {taken[1]}/{needed['east_west']}"]


def _render_last_hand(hand: dict[str, Any] | None) -> list[str]:
    """One line on how the hand before this one came out, or none during the first."""
    if hand is None:
        return []
    side, marks = max(hand["marks_won"].items(), key=lambda won: won[1])
    declaring_side = "north_south" if hand["declarer"] % 2 == 0 else "east_west"
    bid = hand["high_bid"]
    # A bid that names its contract says so itself.
    contract = f"{hand['contract']}, " if bid["contract"] is None else ""
    return [
        f"last hand: {seat_name(hand['declarer'])} bid {_bid_label(bid)} "
        f"({contract}{_trump_label(hand['trump'])}) and "
        f"{'made it' if side == declaring_side else 'was set'}: "
        f"{'NS' if side == 'north_south' else 'EW'} +{marks}"
    ]


def _render_trick(trick: dict[str, Any] | None) -> str:
    if trick is None:
        return "  (no hand in progress)"
    plays = trick["plays"]
    if not plays:
        return "  (no plays yet)"

    lines = []
    for index, play in enumerate(plays):
        suffix = ""
        if index == 0 and trick["declared_suit"] is not None:
            suffix = f"  (led: {_suit_name(trick['declared_suit'])})"
        lines.append(f"  {seat_name(play['seat'])}: {play['domino']}{suffix}")
    if trick["winner"] is not None:
        lines.append(f"  -> {seat_name(trick['winner'])} wins")
    return "\n".join(lines)
