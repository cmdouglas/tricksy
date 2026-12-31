"""House-rule flags shared by ``create-game`` and ``rules save``/``replace`` (ROADMAP.md 3.4,
DESIGN.md §5.1, §7). Which flags there are is up to each game, in :mod:`tricksy.cli.kinds`.

A request body includes a key **only** when its flag was actually given, leaving everything else
absent so the server's own defaults apply - the CLI never restates a default (the same reasoning
``CreateGameRequest``/``model_fields_set`` already applies one level up, to ``house_rules`` vs.
``rule_set_id``).

Also home to ``parse_seat``: not a house rule, but the other small argparse ``type=`` helper
``create-game`` and ``join`` share.
"""

from __future__ import annotations

import argparse
from typing import Any

from .kinds import DEFAULT_KIND, KINDS, CannotSay, kind_named

_SEAT_NAMES: dict[str, int] = {"north": 0, "east": 1, "south": 2, "west": 3}


def add_game_flag(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--game", choices=tuple(KINDS), default=DEFAULT_KIND)


def add_house_rule_flags(parser: argparse.ArgumentParser) -> None:
    for kind in KINDS.values():
        kind.add_house_rule_flags(parser)


def house_rules_body(args: argparse.Namespace, game: str) -> dict[str, Any]:
    """Raises :class:`~tricksy.cli.kinds.CannotSay` if a flag was given that is another game's."""
    for name, kind in KINDS.items():
        if name != game and kind.house_rules_body(args):
            raise CannotSay(f"those are house rules for {name}, and this is {game}")
    return kind_named(game).house_rules_body(args)


def any_house_rule_flag_given(args: argparse.Namespace) -> bool:
    return any(kind.house_rules_body(args) for kind in KINDS.values())


def parse_seat(value: str) -> int:
    lowered = value.lower()
    if lowered in _SEAT_NAMES:
        return _SEAT_NAMES[lowered]
    try:
        seat = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"invalid seat {value!r}, expected 0-3 or north/east/south/west"
        ) from None
    if seat not in range(4):
        raise argparse.ArgumentTypeError(
            f"invalid seat {value!r}, expected 0-3 or north/east/south/west"
        )
    return seat
