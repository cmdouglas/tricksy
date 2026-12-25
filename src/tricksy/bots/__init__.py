"""Bot players (DESIGN.md §13, ROADMAP.md Phase 6).

A bot is a client of the public API that happens to choose its own moves. It may import the rules
from ``tricksy.games.texas42``, because rules are not secret, but nothing from ``tricksy.storage``,
``tricksy.api`` or ``tricksy.cli`` (``tests/bots/test_layering.py``). What it knows about a game in
progress comes only from the projected view, so it cannot see a hand it should not.

``tiles`` numbers the dominoes so a set of them is an ``int``. ``rules`` asks a contract how it
plays and writes the answers into lookup tables, and ``simulator`` plays hands out on those tables
far faster than the engine can. ``knowledge`` reads a view into what this seat knows about the
hidden tiles, ``sampler`` draws complete deals consistent with that, and ``heuristics`` plays each
of them out. ``bidding`` weighs up an auction, and ``policy.choose`` puts it all together: a view
in, a move out.
"""
