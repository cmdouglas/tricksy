"""Per-game rule configuration (DESIGN.md §15.1), set when a game is created and never global."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

from tricksy.games.engine import PrebuiltRules

from .cards import DECK_NAMES, DeckName

#: The least and the most each number may be, both allowed. For showing to clients as well.
LIMITS: Final[Mapping[str, tuple[int, int]]] = {
    "points_to_win": (100, 1000),
    "bags_per_penalty": (5, 20),
    "bag_penalty": (0, 200),
    "losing_score": (-1000, -100),
    "blind_nil_behind": (0, 500),
}
#: Those that may be ``None``, which leaves the rule out.
OPTIONAL: Final = frozenset({"losing_score", "blind_nil_behind"})


@dataclass(frozen=True, slots=True)
class HouseRules:
    points_to_win: int = 500
    #: Whether 0 may be bid. If not, the least is 1.
    nil: bool = True
    bags_per_penalty: int = 10
    #: What a side loses each time its bags reach ``bags_per_penalty``. At 0, bags cost nothing.
    bag_penalty: int = 100
    #: A side that falls this low ends the game. ``None`` lets it fall forever.
    losing_score: int | None = None
    deck: DeckName = "standard"
    #: Whether whoever holds the lowest club leads it to the first trick, rather than the player to
    #: the dealer's left leading what they like.
    lowest_club_leads: bool = False
    #: How many points behind a side must be for its players to bid blind nil: a nil bid before
    #: seeing one's hand. ``None`` for no blind nil. It does not depend on ``nil``.
    blind_nil_behind: int | None = None

    def __post_init__(self) -> None:
        for name, (least, most) in LIMITS.items():
            value = getattr(self, name)
            if value is None and name in OPTIONAL:
                continue
            if not least <= value <= most:
                raise ValueError(f"{name} must be from {least} to {most}, got {value}")
        if self.deck not in DECK_NAMES:
            raise ValueError(f"deck must be one of {DECK_NAMES}, got {self.deck!r}")


def validate_house_rules(rules: HouseRules) -> None:
    """Nothing is left to check: rules that make no sense cannot be constructed."""


PREBUILT_RULES: Final = (
    PrebuiltRules("spades-default", "Default", HouseRules()),
    PrebuiltRules("spades-jokers", "Jokers", HouseRules(deck="jokers")),
)
