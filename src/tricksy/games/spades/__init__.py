"""Pure spades rules engine (DESIGN.md §15.1): four players in two partnerships.

Like every engine it does no I/O, and imports nothing from the rest of ``tricksy`` outside
``tricksy.games``, nor from another engine. Nothing uses it yet (ROADMAP.md Phase 9).
"""

from __future__ import annotations

from typing import Final

from .events import events_for_move, hand_dealt_event, move_for_event
from .game import apply_move, legal_moves, new_game
from .house_rules import HouseRules
from .projection import project, review

#: What this game is called on disk and on the wire.
GAME_KIND: Final[str] = "spades"

__all__ = [
    "GAME_KIND",
    "HouseRules",
    "apply_move",
    "events_for_move",
    "hand_dealt_event",
    "legal_moves",
    "move_for_event",
    "new_game",
    "project",
    "review",
]
