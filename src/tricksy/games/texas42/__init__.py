"""Pure Texas 42 rules engine (DESIGN.md §5).

This package must stay free of I/O, AWS SDK calls and any dependency on ``tricksy.storage``,
``tricksy.api`` or ``tricksy.cli``: it takes a state plus a proposed move and returns a new state
or raises. That is what keeps the rules testable in isolation and reusable behind any client.

The names below are this engine's whole public surface. Among them is everything that
:class:`tricksy.games.engine.Engine` asks for, so this package is itself what the registry holds.
"""

from __future__ import annotations

from typing import Final

from .contracts import validate_house_rules
from .dominoes import FULL_SET, Domino, parse
from .errors import IllegalMove, OutOfTurn, RulesError, UnknownContract
from .events import dealt_order, events_for_move, move_for_event, opening_event
from .game import apply_move, legal_moves, new_game, standing
from .house_rules import DEFAULT_CONTRACTS, DEFAULT_MARKS_TO_WIN, PREBUILT_RULES, HouseRules
from .projection import project, review
from .scoring import COUNT_VALUES, HAND_COUNT_TOTAL, MAX_HAND_POINTS, count_value
from .state import GameState, HandState, Phase, Seat, Team, Trick
from .suits import Suit, Trump, follows, is_trump, led_suit, rank_in_suit

#: What this game is called on disk and on the wire, where it is already written down.
GAME_KIND: Final[str] = "texas42"

SEAT_COUNT: Final = len(Seat)

__all__ = [
    "COUNT_VALUES",
    "DEFAULT_CONTRACTS",
    "DEFAULT_MARKS_TO_WIN",
    "FULL_SET",
    "GAME_KIND",
    "HAND_COUNT_TOTAL",
    "MAX_HAND_POINTS",
    "PREBUILT_RULES",
    "SEAT_COUNT",
    "Domino",
    "GameState",
    "HandState",
    "HouseRules",
    "IllegalMove",
    "OutOfTurn",
    "Phase",
    "RulesError",
    "Seat",
    "Suit",
    "Team",
    "Trick",
    "Trump",
    "UnknownContract",
    "apply_move",
    "count_value",
    "dealt_order",
    "events_for_move",
    "follows",
    "is_trump",
    "led_suit",
    "legal_moves",
    "move_for_event",
    "new_game",
    "opening_event",
    "parse",
    "project",
    "rank_in_suit",
    "review",
    "standing",
    "validate_house_rules",
]
