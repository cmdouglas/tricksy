"""Where each game's rules engine lives.

:mod:`tricksy.games.texas42` is the one people can play. :mod:`tricksy.games.spades` is complete,
but is not in the :mod:`.registry` yet (ROADMAP.md Phase 9), so nothing can start a game of it.

The engines share no rules. What is here beside them is only what means the same in any game: who is
playing (:mod:`.ids`), how a move is refused (:mod:`.errors`) and what the server asks of an engine
(:mod:`.engine`). See DESIGN.md §15.2.
"""
