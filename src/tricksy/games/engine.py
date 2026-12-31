"""What the server needs of any game (DESIGN.md §15.2).

A game's own package is its engine: :mod:`tricksy.games.texas42` has everything named here, so the
module itself goes in the registry. States, moves, rules and events are ``Any`` because each game
has its own, and whoever holds one only hands it back to the engine it came from. Within an engine
they are real types.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from random import Random
from typing import Any, Protocol

from .ids import GameId, PlayerId


@dataclass(frozen=True, slots=True)
class Standing:
    """What everybody may know of a game without looking at its state, which holds every hand."""

    #: By seat, in whatever type the engine has for one. All of them are ``int``.
    players: Mapping[Any, PlayerId]
    #: The seat whose turn it is. ``None`` once the game is over.
    to_act: int | None
    is_over: bool
    #: Each side's score, under the name it goes by. No reader needs to know what the sides are.
    scores: Mapping[str, int]


@dataclass(frozen=True, slots=True)
class PrebuiltRules:
    """A rule set that comes with the game. ``rule_set_id`` is unique over all of them."""

    rule_set_id: str
    name: str
    rules: Any


class Engine(Protocol):
    @property
    def GAME_KIND(self) -> str:
        """What the game is called on disk and on the wire."""

    @property
    def SEAT_COUNT(self) -> int: ...

    @property
    def PREBUILT_RULES(self) -> tuple[PrebuiltRules, ...]:
        """In the order to list them, the usual rules first."""

    def validate_house_rules(self, rules: Any, /) -> None:
        """Raises :class:`~tricksy.games.errors.RulesError` for rules no game could be played by."""

    def new_game(
        self, game_id: GameId, players: Mapping[Any, PlayerId], config: Any, *, rng: Random
    ) -> Any:
        """Must deal with one ``rng.shuffle`` of a whole deck, as must ``apply_move`` for every
        later hand. Replay depends on it: see :mod:`tricksy.storage.replay`."""

    def apply_move(self, state: Any, move: Any, *, rng: Random) -> Any: ...

    def project(self, state: Any, player_id: PlayerId) -> dict[str, Any]:
        """What this player may see: the one gate for hidden information (invariant 5)."""

    def review(self, state: Any, events: Sequence[Any]) -> list[dict[str, Any]]:
        """A finished game's hands. Raises :class:`~tricksy.games.errors.GameNotOver` before."""

    def standing(self, state: Any) -> Standing: ...

    def opening_event(self, state: Any) -> Any:
        """The deal that ``state``, a new game, began with."""

    def events_for_move(
        self, state_before: Any, move: Any, state_after: Any
    ) -> tuple[Any, ...]: ...

    def move_for_event(self, event: Any) -> Any:
        """The move ``event`` records, or ``None`` for a deal, which nobody made."""

    def dealt_order(self, event: Any) -> list[Any] | None:
        """The shuffled deck that a deal came from, or ``None`` if ``event`` is not a deal."""
