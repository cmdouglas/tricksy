"""What a player can propose. What the log keeps of it is in :mod:`tricksy.games.spades.events`."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from tricksy.games.ids import PlayerId

from .cards import Card


@dataclass(frozen=True, slots=True)
class PlaceBid:
    """How many tricks the player expects to take. 0 is nil: a promise to take none."""

    actor: PlayerId
    tricks: int
    kind: Literal["BID"] = "BID"


@dataclass(frozen=True, slots=True)
class PlayCard:
    actor: PlayerId
    card: Card
    kind: Literal["PLAY_CARD"] = "PLAY_CARD"


type Move = PlaceBid | PlayCard
