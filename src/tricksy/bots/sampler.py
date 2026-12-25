"""Drawing complete deals that fit what a seat knows (DESIGN.md §13.2).

Dealing at random and rejecting what does not fit gets slow exactly when a lot is known, and can
fail outright. Handing out tiles one at a time never fails for long, but favours some deals over
others. This counts instead: tiles that the same seats could hold are interchangeable, so there are
few enough distinct ways to share them out that every one can be counted up front. Drawing in
proportion to those counts makes every consistent deal equally likely, with no retries.

The real deal always fits what is known, so there is always at least one to draw. Finding none means
the knowledge is wrong, and :class:`DealSampler` raises rather than carrying on.
"""

from __future__ import annotations

from itertools import accumulate
from math import comb
from random import Random

from tricksy.games.texas42.state import Seat

from .knowledge import Knowledge
from .tiles import DOUBLES, tiles_in

#: How many tiles go to each of the three other seats.
type _Split = tuple[int, int, int]


class DealSampler:
    """Uniform draws from the deals consistent with one :class:`Knowledge`."""

    def __init__(self, knowledge: Knowledge) -> None:
        self._knowledge = knowledge
        self._seats = tuple(seat for seat in range(len(Seat)) if seat != knowledge.seat)

        groups: dict[tuple[bool, tuple[bool, ...]], list[int]] = {}
        for tile in tiles_in(knowledge.unseen):
            can_hold = tuple(not knowledge.ruled_out[seat] >> tile & 1 for seat in self._seats)
            groups.setdefault((not DOUBLES >> tile & 1, can_hold), []).append(tile)
        # Doubles first, so that once they are dealt the seats' minimums can be checked and
        # forgotten.
        self._groups = [(can_hold, tiles) for (_, can_hold), tiles in sorted(groups.items())]
        self._double_groups = sum(1 for is_plain, _ in groups if not is_plain)

        self._counts: dict[tuple[int, _Split], int] = {}
        self._choices: dict[tuple[int, _Split], tuple[list[_Split], list[int]]] = {}
        first, second, third = (knowledge.sizes[seat] for seat in self._seats)
        self._room: _Split = (first, second, third)
        #: How many deals are consistent with what is known.
        self.count = self._count(0, self._room)
        if self.count == 0:
            raise ValueError(f"no deal is consistent with {knowledge}")

    def sample(self, rng: Random) -> list[int]:
        """A complete deal: each seat's hand, this seat's own included."""
        hands = [0] * len(Seat)
        hands[self._knowledge.seat] = self._knowledge.hand
        room = self._room
        for index, (_, tiles) in enumerate(self._groups):
            splits, weights = self._splits(index, room)
            split = splits[0] if len(splits) == 1 else rng.choices(splits, cum_weights=weights)[0]
            shuffled = rng.sample(tiles, len(tiles))
            start = 0
            for seat, size in zip(self._seats, split, strict=True):
                for tile in shuffled[start : start + size]:
                    hands[seat] |= 1 << tile
                start += size
            room = _less(room, split)
        return hands

    def _count(self, index: int, room: _Split) -> int:
        """Ways to deal the groups from ``index`` on into the ``room`` each seat has left."""
        if index == self._double_groups and not self._enough_doubles(room):
            return 0
        if index == len(self._groups):
            return int(room == (0, 0, 0))
        key = (index, room)
        if key not in self._counts:
            weights = self._splits(index, room)[1]
            self._counts[key] = weights[-1] if weights else 0
        return self._counts[key]

    def _splits(self, index: int, room: _Split) -> tuple[list[_Split], list[int]]:
        """How group ``index`` can be shared out, with the running total of deals each allows."""
        key = (index, room)
        if key not in self._choices:
            can_hold, tiles = self._groups[index]
            size = len(tiles)
            most = [min(size, r) if can else 0 for r, can in zip(room, can_hold, strict=True)]
            splits: list[_Split] = []
            weights: list[int] = []
            for a in range(most[0] + 1):
                for b in range(min(most[1], size - a) + 1):
                    c = size - a - b
                    if c > most[2]:
                        continue
                    rest = self._count(index + 1, _less(room, (a, b, c)))
                    if rest:
                        splits.append((a, b, c))
                        weights.append(comb(size, a) * comb(size - a, b) * rest)
            self._choices[key] = splits, list(accumulate(weights))
        return self._choices[key]

    def _enough_doubles(self, room: _Split) -> bool:
        """With every double dealt and nothing else, the room used up is the doubles held."""
        minimums = self._knowledge.min_doubles
        return all(
            size - left >= minimums[seat]
            for seat, size, left in zip(self._seats, self._room, room, strict=True)
        )


def _less(room: _Split, split: _Split) -> _Split:
    return room[0] - split[0], room[1] - split[1], room[2] - split[2]
