"""``status``, ``games``, ``bid``, ``declare``, ``play`` (ROADMAP.md 3.5, DESIGN.md §7).

``bid`` and ``play`` mean something different in each game, so every move reads the table first to
learn which game it is, and leaves the rest to that game's module in :mod:`tricksy.cli.kinds`.

All of them post to one endpoint, where the ``kind`` in the body says which move it is. They are
separate commands because they are different things to *type*, not different things to send.

``bid``'s token is parsed once the game is known, and because ``--contract`` is only valid beside
some of them, which an argparse ``type=`` callable could not see. ``declare``'s token has neither
trouble, being only 42's, so it is a ``type=`` callable.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable
from typing import Any

from tricksy.cli import render
from tricksy.cli.command import Command
from tricksy.cli.context import build_client, emit
from tricksy.cli.kinds import CannotSay, Kind, kind_named
from tricksy.cli.kinds.texas42 import parse_suit


def _configure_status(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("code")


def _status(args: argparse.Namespace) -> int:
    client, _ = build_client(args)
    response = client.request("GET", f"/games/{args.code}")
    emit(args, response, render.render_game)
    return 0


def _games(args: argparse.Namespace) -> int:
    client, _ = build_client(args)
    response = client.request("GET", "/players/me/games")
    emit(args, response, render.render_games_list)
    return 0


def _submit(args: argparse.Namespace, body_for: Callable[[Kind], dict[str, Any]]) -> int:
    client, _ = build_client(args)
    game = client.request("GET", f"/games/{args.code}")
    try:
        body = body_for(kind_named(game["kind"]))
    except CannotSay as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    response = client.request("POST", f"/games/{args.code}/moves", json=body, idempotent=True)
    emit(args, response, render.render_game)
    return 0


def _configure_bid(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("code")
    parser.add_argument(
        "token",
        metavar="bid",
        help="texas42: 32, pass, N-marks, confirm or decline; spades: 4 or nil",
    )
    parser.add_argument("--contract", default=None, help="texas42: what a marks bid is for")


def _bid(args: argparse.Namespace) -> int:
    return _submit(args, lambda kind: kind.parse_bid(args.token, args.contract))


def _configure_declare(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("code")
    parser.add_argument("what", type=_parse_declaration, metavar="trump=<suit>|nello|sevens|...")


def _declare(args: argparse.Namespace) -> int:
    return _submit(args, lambda kind: kind.parse_declaration(args.what))


def _parse_declaration(raw: str) -> dict[str, Any]:
    """``trump=<suit>``, or a contract by name. The server knows which contracts there are."""
    key, eq, value = raw.partition("=")
    if not eq:
        return {"contract": raw.lower()}
    if key != "trump":
        raise argparse.ArgumentTypeError(f"invalid {raw!r}, expected trump=<suit> or a contract")
    return {"trump": parse_suit(value)}


def _configure_play(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("code")
    parser.add_argument("piece", help="a domino such as 6-4, or a card such as QS or BJ")
    # No "none" spelling here, unlike declare's trump=: a declared lead is either named via
    # --declare or omitted entirely, never explicitly declared absent.
    parser.add_argument(
        "--declare",
        dest="declared_suit",
        type=parse_suit,
        default=None,
        help="texas42: which end of the domino is the suit led",
    )


def _play(args: argparse.Namespace) -> int:
    return _submit(args, lambda kind: kind.parse_play(args.piece, args.declared_suit))


COMMANDS: tuple[Command, ...] = (
    Command(
        name="status",
        help="show a table's current state",
        configure=_configure_status,
        handler=_status,
    ),
    Command(
        name="games",
        help="list your games",
        configure=lambda parser: None,
        handler=_games,
    ),
    Command(
        name="bid",
        help="bid, pass, or answer a plunge confirmation",
        configure=_configure_bid,
        handler=_bid,
    ),
    Command(
        name="declare",
        help="texas42: name trump, or a contract such as nello, after winning the bid",
        configure=_configure_declare,
        handler=_declare,
    ),
    Command(
        name="play",
        help="play a domino or a card",
        configure=_configure_play,
        handler=_play,
    ),
)
