"""The bot that plays Texas 42 (DESIGN.md §13.2).

``tiles`` numbers the dominoes so a set of them is an ``int``. ``rules`` asks a contract how it
plays and writes the answers into lookup tables, and ``simulator`` plays hands out on those tables
far faster than the engine can. ``knowledge`` reads a view into what this seat knows about the
hidden tiles, ``..sampler`` draws complete deals consistent with that, and ``heuristics`` plays each
of them out. ``bidding`` weighs up an auction, and ``policy.choose`` puts it all together: a view
in, a move out.
"""

from __future__ import annotations

from collections.abc import Mapping
from random import Random
from typing import Any

from tricksy.games.texas42.house_rules import HouseRules

from . import policy


def choose(view: Mapping[str, Any], house_rules: Mapping[str, Any], rng: Random) -> dict[str, Any]:
    """:func:`.policy.choose`, with the rules as the API sends them."""
    contracts = frozenset(house_rules["enabled_contracts"])
    return policy.choose(view, HouseRules(**{**house_rules, "enabled_contracts": contracts}), rng)
