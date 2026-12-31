"""The games there are, by ``kind``. Each layer that treats them differently has a table like this
one, and nothing outside those tables may branch on ``kind`` (DESIGN.md §15.2)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Final

from . import spades, texas42
from .engine import Engine

#: What an item stored before there was a ``kind`` holds, and what a client that does not say means.
DEFAULT_KIND: Final = texas42.GAME_KIND

ENGINES: Final[Mapping[str, Engine]] = {
    texas42.GAME_KIND: texas42,
    spades.GAME_KIND: spades,
}
