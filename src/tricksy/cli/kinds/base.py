"""What a command needs of any game. The module for a game is its :class:`Kind`."""

from __future__ import annotations

import argparse
from collections.abc import Callable
from typing import Any, Final, Protocol

_SEATS: Final = ("north", "east", "south", "west")

NO_HAND: Final = "(no hand dealt yet)"


class CannotSay(Exception):
    """What was typed means nothing in this game. The message says what would."""


class Kind(Protocol):
    def render_view(self, view: dict[str, Any], /) -> str: ...

    def render_house_rules(self, rules: dict[str, Any], /) -> str: ...

    def summarize_house_rules(self, rules: dict[str, Any], /) -> str:
        """A few words, to tell one set from another in a list."""

    def move_command(self, move: dict[str, Any], game_id: str, /) -> str:
        """The command that would make ``move``, one of a view's ``legal_moves``."""

    def parse_bid(self, token: str, contract: str | None, /) -> dict[str, Any]:
        """The body for ``bid``. Like the two below it raises :class:`CannotSay`."""

    def parse_declaration(self, what: dict[str, Any], /) -> dict[str, Any]: ...

    def parse_play(self, piece: str, declared_suit: int | None, /) -> dict[str, Any]: ...

    def add_house_rule_flags(self, parser: argparse.ArgumentParser, /) -> None:
        """Every game's flags are on one parser, so no two may share a name or a ``dest``."""

    def house_rules_body(self, args: argparse.Namespace, /) -> dict[str, Any]:
        """Only what was given, so that the server's own defaults apply to the rest."""


def seat_name(seat: int | None) -> str:
    return "-" if seat is None else _SEATS[seat]


def render_legal_moves(view: dict[str, Any], command: Callable[[dict[str, Any], str], str]) -> str:
    """The server has already decided what is legal. This only says how to type it."""
    if not view["legal_moves"]:
        return "  (nothing to do - not your turn)"
    return "\n".join(f"  {command(move, view['game_id'])}" for move in view["legal_moves"])
