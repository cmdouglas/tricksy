"""Where each game's rules engine lives.

:mod:`tricksy.games.texas42` is the one people can play. :mod:`tricksy.games.spades` is complete,
but nothing outside this package uses it yet (ROADMAP.md Phase 9), and **nothing dispatches on
which**.

The engines share no rules. What is here beside them is only what means the same in any game: who is
playing (:mod:`.ids`) and how a move is refused (:mod:`.errors`). See DESIGN.md §15.2.
"""
