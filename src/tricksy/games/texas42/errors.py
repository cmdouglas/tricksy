"""Errors raised by the engine: the ones every game has, and 42's own."""

from __future__ import annotations

from tricksy.games.errors import GameNotOver, IllegalMove, OutOfTurn, RulesError

__all__ = ["GameNotOver", "IllegalMove", "OutOfTurn", "RulesError", "UnknownContract"]


class UnknownContract(RulesError):
    """No contract is registered under that name, or it is disabled for this game."""
