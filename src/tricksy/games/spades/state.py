"""Game state data shapes. All frozen: a move returns new state (DESIGN.md §4.1)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import IntEnum, StrEnum
from typing import Final

from tricksy.games.ids import GameId, PlayerId

from .cards import Card
from .house_rules import HouseRules

TRICKS_PER_HAND: Final = 13


class Seat(IntEnum):
    """Seats clockwise, which is the way play goes. Partners sit across: 0+2 play 1+3."""

    NORTH = 0
    EAST = 1
    SOUTH = 2
    WEST = 3


class Team(IntEnum):
    NORTH_SOUTH = 0
    EAST_WEST = 1


class Phase(StrEnum):
    BIDDING = "BIDDING"
    PLAYING = "PLAYING"
    GAME_OVER = "GAME_OVER"


def team_of(seat: Seat) -> Team:
    return Team(seat % 2)


def next_seat(seat: Seat) -> Seat:
    return Seat((seat + 1) % len(Seat))


def seat_of(state: GameState, player_id: PlayerId) -> Seat:
    """The seat a player occupies in this game. Raises ``KeyError`` if they are not seated."""
    for seat, seated_player in state.players.items():
        if seated_player == player_id:
            return seat
    raise KeyError(f"{player_id!r} is not seated in game {state.game_id!r}")


@dataclass(frozen=True, slots=True)
class Bid:
    bidder: Seat
    tricks: int
    #: A nil bid before its bidder had seen their hand.
    blind: bool = False

    @property
    def is_nil(self) -> bool:
        return self.tricks == 0


@dataclass(frozen=True, slots=True)
class PlayedCard:
    seat: Seat
    card: Card


@dataclass(frozen=True, slots=True)
class Trick:
    plays: tuple[PlayedCard, ...] = ()
    winner: Seat | None = None


@dataclass(frozen=True, slots=True)
class HandState:
    """One hand: the deal, the four bids, and the tricks."""

    dealer: Seat
    #: What each seat still holds.
    hands: Mapping[Seat, tuple[Card, ...]]
    bids: tuple[Bid, ...] = ()
    completed_tricks: tuple[Trick, ...] = ()
    current_trick: Trick = Trick()
    #: Whether the seat now to bid could have done so blind and has looked instead.
    has_looked: bool = False


@dataclass(frozen=True, slots=True)
class Score:
    """A side's running total."""

    points: int = 0
    #: Bags since the last penalty. Its own count, never read off the last digit of ``points``.
    bags: int = 0


@dataclass(frozen=True, slots=True)
class HandResult:
    """What one hand did to one side's score, in the parts a scorekeeper would write down."""

    #: Ten a trick for the side's bid, won or lost. 0 if both of them bid nil.
    bid_points: int
    #: 100 for each nil, or 200 if it was blind, won or lost.
    nil_points: int
    #: Tricks over, each also worth a point.
    bags: int
    #: What reaching ``bags_per_penalty`` cost, as 0 or less.
    penalty: int

    @property
    def points(self) -> int:
        return self.bid_points + self.nil_points + self.bags + self.penalty


@dataclass(frozen=True, slots=True)
class FinishedHand:
    """A hand that has been played out and scored. All of it was public at the table."""

    dealer: Seat
    bids: tuple[Bid, ...]
    tricks: tuple[Trick, ...]
    results: Mapping[Team, HandResult]


@dataclass(frozen=True, slots=True)
class GameState:
    """Full server-side state, including every hand. Never sent to a client as it is - see
    :func:`tricksy.games.spades.projection.project`."""

    game_id: GameId
    config: HouseRules
    players: Mapping[Seat, PlayerId]
    phase: Phase = Phase.BIDDING
    scores: Mapping[Team, Score] = field(default_factory=lambda: dict.fromkeys(Team, Score()))
    hand: HandState | None = None
    to_act: Seat | None = None
    #: The hand before this one. The move that ends a hand also deals the next, so without this
    #: nobody would ever see a hand's last card or its result.
    last_hand: FinishedHand | None = None
