"""How the API speaks of each game, by ``kind`` (DESIGN.md §15.2)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Final

from tricksy.games.spades import GAME_KIND as SPADES
from tricksy.games.texas42 import GAME_KIND as TEXAS42

from . import spades, texas42
from .base import Kind

__all__ = ["KINDS", "Kind"]

KINDS: Final[Mapping[str, Kind]] = {TEXAS42: texas42, SPADES: spades}
