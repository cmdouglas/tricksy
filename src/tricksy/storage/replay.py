"""Rebuilds a game's state from its event log (ROADMAP.md 1.2), replaying through the same
``new_game``/``apply_move`` path live play uses so replay and play cannot diverge.

The one wrinkle: a deal is logged as its *result*, not as an RNG seed (deals must survive changes to
the shuffle itself), but the engine deals by calling ``rng.shuffle()``. ``_ReplayRandom`` below is a
``Random`` whose ``shuffle`` deterministically replays the recorded deals instead of randomizing, so
the real dealing code runs unmodified.

**This is a contract with every engine's dealer, and it is not enforceable by types.** Replay is
correct only while a hand is dealt by calling ``rng.shuffle`` **exactly once** on the whole deck,
and slicing the result in the order the engine's ``dealt_order`` puts a recorded deal back into. A
dealer that shuffled twice, drew one at a time, or dealt in a different seat order would not fail
here; it would silently replay a *different* game. See DESIGN.md §11.1.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping, MutableSequence, Sequence
from random import Random
from typing import Any

from tricksy.games.ids import GameId, PlayerId
from tricksy.games.registry import DEFAULT_KIND, ENGINES


class _ReplayRandom(Random):
    """Feeds the dealer's ``rng.shuffle(deck)`` calls the recorded deals in order, instead of
    actually randomizing - the trick that lets replay reuse the real dealing code path."""

    def __init__(self, deals: Iterator[list[Any]]) -> None:
        super().__init__()
        self._deals = deals

    def shuffle(self, x: MutableSequence[Any]) -> None:
        x[:] = next(self._deals)


def replay(
    game_id: GameId,
    players: Mapping[Any, PlayerId],
    config: Any,
    events: Sequence[Any],
    *,
    kind: str = DEFAULT_KIND,
) -> Any:
    """Reconstructs the state that results from ``events``. ``game_id``, ``players``, ``config`` and
    ``kind`` come from the ``META`` item (DESIGN.md §4.1), not the event log itself, so they're
    required here rather than derived from ``events``.
    """
    engine = ENGINES[kind]
    if not events or engine.dealt_order(events[0]) is None:
        raise ValueError("an event log must open with a HAND_DEALT event")

    deals = (deck for event in events if (deck := engine.dealt_order(event)) is not None)
    rng = _ReplayRandom(deals)
    state = engine.new_game(game_id, players, config, rng=rng)

    for event in events[1:]:
        move = engine.move_for_event(event)
        if move is not None:
            state = engine.apply_move(state, move, rng=rng)
    return state
