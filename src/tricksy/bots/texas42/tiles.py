"""Tiles as small integers, and sets of tiles as bitmasks.

A tile is its index in ``FULL_SET``; a hand, or any other set of tiles, is an ``int`` with those
bits set. Copying a hand is then free and "which of my tiles follow suit" is one ``&``, which is
where most of the simulator's speed comes from.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Final

from tricksy.games.texas42.dominoes import FULL_SET, Domino
from tricksy.games.texas42.scoring import count_value

TILE_COUNT: Final = len(FULL_SET)
ALL_TILES: Final = (1 << TILE_COUNT) - 1

_INDEX: Final[dict[Domino, int]] = {domino: index for index, domino in enumerate(FULL_SET)}

#: Count points carried by each tile, by index.
COUNTS: Final[tuple[int, ...]] = tuple(count_value(domino) for domino in FULL_SET)


def index_of(domino: Domino) -> int:
    return _INDEX[domino]


def mask_of(dominoes: Iterable[Domino]) -> int:
    mask = 0
    for domino in dominoes:
        mask |= 1 << _INDEX[domino]
    return mask


def tiles_in(mask: int) -> list[int]:
    """The tile indices in ``mask``, lowest first."""
    tiles = []
    while mask:
        low = mask & -mask
        tiles.append(low.bit_length() - 1)
        mask ^= low
    return tiles


DOUBLES: Final = mask_of(domino for domino in FULL_SET if domino.is_double)
