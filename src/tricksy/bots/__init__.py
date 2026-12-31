"""Bot players (DESIGN.md §13, ROADMAP.md Phase 6), a package for each game by ``kind``.

A bot is a client of the public API that happens to choose its own moves. It may import the rules
from ``tricksy.games``, because rules are not secret, but nothing from ``tricksy.storage``,
``tricksy.api`` or ``tricksy.cli`` (``tests/bots/test_layering.py``). What it knows about a game in
progress comes only from the projected view, so it cannot see a hand it should not.
"""

from __future__ import annotations

from collections.abc import Mapping
from random import Random
from typing import Any, Final, Protocol

from tricksy.games.spades import GAME_KIND as SPADES
from tricksy.games.texas42 import GAME_KIND as TEXAS42

from . import spades, texas42


class Bot(Protocol):
    def choose(
        self, view: Mapping[str, Any], house_rules: Mapping[str, Any], rng: Random
    ) -> dict[str, Any]:
        """The move to make, one of ``view["legal_moves"]``. ``house_rules`` is as the API sends
        it."""


#: A game may be missing, and then its tables take no bots.
BOTS: Final[Mapping[str, Bot]] = {SPADES: spades, TEXAS42: texas42}
