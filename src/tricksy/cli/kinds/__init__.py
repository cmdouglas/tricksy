"""How each game looks and is spoken of in a terminal, by ``kind`` (DESIGN.md §15.2).

The names are the server's, written out here because the CLI may not import an engine.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Final

from tricksy.cli.api import ApiError

from . import spades, texas42
from .base import CannotSay, Kind

__all__ = ["DEFAULT_KIND", "KINDS", "CannotSay", "Kind", "kind_named"]

DEFAULT_KIND: Final = "texas42"

KINDS: Final[Mapping[str, Kind]] = {DEFAULT_KIND: texas42, "spades": spades}


def kind_named(name: str) -> Kind:
    """Raises :class:`~tricksy.cli.api.ApiError` for a game that a newer server has."""
    if name not in KINDS:
        raise ApiError(0, "UNKNOWN_GAME", f"this version of tricksy cannot play {name}")
    return KINDS[name]
