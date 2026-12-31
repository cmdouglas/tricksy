"""Measuring one policy against another, for any game.

Every deal is played twice, with the policies swapping sides in between, so luck of the deal cancels
and what is left is the difference between them. Each game's own ``tournament.py`` says how a deal
or a game is played.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from math import sqrt
from statistics import fmean, stdev


@dataclass(frozen=True, slots=True)
class Lead:
    """What each policy averaged from the same seats, and the difference with the half-width of its
    95% confidence interval."""

    count: int
    first: float
    second: float
    lead: float
    margin: float


def spread[T](play: Callable[[str], T], seeds: Sequence[str], workers: int) -> list[T]:
    """``play`` for every seed, over that many processes, which does not change the result."""
    if not workers:
        return [play(seed) for seed in seeds]
    with ProcessPoolExecutor(workers) as pool:
        return list(pool.map(play, seeds, chunksize=max(1, min(8, len(seeds) // workers // 4))))


def lead_of(pairs: Sequence[tuple[float, float]]) -> Lead:
    """From what each policy made of each deal."""
    differences = [first - second for first, second in pairs]
    return Lead(
        count=len(pairs),
        first=fmean(first for first, _ in pairs),
        second=fmean(second for _, second in pairs),
        lead=fmean(differences),
        margin=1.96 * stdev(differences) / sqrt(len(pairs)),
    )
