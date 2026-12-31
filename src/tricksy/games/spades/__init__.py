"""Pure spades rules engine (DESIGN.md §15.1): four players in two partnerships.

Like every engine it does no I/O, and imports nothing from the rest of ``tricksy`` outside
``tricksy.games``, nor from another engine. It has everything that
:class:`tricksy.games.engine.Engine` asks for, so this package is itself what the registry holds.
"""

from __future__ import annotations

from typing import Final

from .events import dealt_order, events_for_move, move_for_event, opening_event
from .game import apply_move, new_game, standing
from .house_rules import PREBUILT_RULES, HouseRules, validate_house_rules
from .projection import project, review
from .state import Seat

#: What this game is called on disk and on the wire.
GAME_KIND: Final[str] = "spades"

SEAT_COUNT: Final = len(Seat)

__all__ = [
    "GAME_KIND",
    "PREBUILT_RULES",
    "SEAT_COUNT",
    "HouseRules",
    "apply_move",
    "dealt_order",
    "events_for_move",
    "move_for_event",
    "new_game",
    "opening_event",
    "project",
    "review",
    "standing",
    "validate_house_rules",
]
