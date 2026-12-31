"""The bot that plays spades (DESIGN.md §15.4). It has the parts that 42's has, and works the same
way.

``cards`` numbers the cards so a set of them is an ``int``. ``simulator`` plays hands out far faster
than the engine can, ``knowledge`` reads a view into what this seat knows about the hidden cards,
and ``..sampler`` draws complete deals consistent with that. ``heuristics`` plays each of them out,
and ``prospects`` says how good the result is. ``bidding`` chooses a bid, and ``policy.choose`` puts
it all together: a view in, a move out.
"""

from __future__ import annotations

from collections.abc import Mapping
from random import Random
from typing import Any

from tricksy.games.spades.house_rules import HouseRules

from . import policy


def choose(view: Mapping[str, Any], house_rules: Mapping[str, Any], rng: Random) -> dict[str, Any]:
    """:func:`.policy.choose`, with the rules as the API sends them."""
    return policy.choose(view, HouseRules(**house_rules), rng)
