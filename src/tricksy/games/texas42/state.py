"""Game state data shapes.

Everything here is a frozen dataclass: the engine returns new state rather than mutating, so a state
can be replayed, cached and compared safely (DESIGN.md §4.1). Behaviour lives in
:mod:`tricksy.games.texas42.bidding`, :mod:`tricksy.games.texas42.tricks` and the contract
strategies.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import IntEnum, StrEnum

from tricksy.games.ids import GameId as GameId
from tricksy.games.ids import PlayerId as PlayerId

from .dominoes import Domino
from .house_rules import HouseRules
from .scoring import POINT_PER_TRICK, count_of
from .suits import Suit, Trump


class Seat(IntEnum):
    """Seats clockwise. Partners sit across from each other: 0+2 play 1+3."""

    NORTH = 0
    EAST = 1
    SOUTH = 2
    WEST = 3


class Team(IntEnum):
    NORTH_SOUTH = 0
    EAST_WEST = 1


class Phase(StrEnum):
    BIDDING = "BIDDING"
    DECLARING = "DECLARING"
    PLAYING = "PLAYING"
    HAND_COMPLETE = "HAND_COMPLETE"
    GAME_OVER = "GAME_OVER"


def team_of(seat: Seat) -> Team:
    return Team(seat % 2)


def other_team(team: Team) -> Team:
    return Team((team + 1) % 2)


def partner_of(seat: Seat) -> Seat:
    return Seat((seat + 2) % 4)


def seat_of(state: GameState, player_id: PlayerId) -> Seat:
    """The seat a player occupies in this game. Raises ``KeyError`` if they are not seated."""
    for seat, seated_player in state.players.items():
        if seated_player == player_id:
            return seat
    raise KeyError(f"{player_id!r} is not seated in game {state.game_id!r}")


@dataclass(frozen=True, slots=True)
class Bid:
    """One auction entry. A pass has neither ``points`` nor ``marks`` set.

    Exactly one of ``points`` (30-42) and ``marks`` (1+) is set on a live bid. ``contract`` is set
    only when the bid had to name it, for the partner to confirm. Everybody sees a bid, so any other
    mark bid must not say which contract it is for (DESIGN.md §12).
    """

    bidder: Seat
    contract: str | None = None
    points: int | None = None
    marks: int | None = None

    @property
    def is_pass(self) -> bool:
        return self.points is None and self.marks is None


@dataclass(frozen=True, slots=True)
class PlayedDomino:
    seat: Seat
    domino: Domino


@dataclass(frozen=True, slots=True)
class Trick:
    plays: tuple[PlayedDomino, ...] = ()
    #: The leader's declared suit, if they made one (DESIGN.md §5.2). ``None`` means "apply the
    #: default higher-end rule" - the suit is then no longer recoverable from the tile alone, so
    #: this rides on the trick rather than being derived.
    declared_suit: Suit | None = None
    winner: Seat | None = None

    @property
    def points(self) -> int:
        """What a finished trick is worth to the side that took it."""
        return count_of(tuple(play.domino for play in self.plays)) + POINT_PER_TRICK


@dataclass(frozen=True, slots=True)
class PendingBid:
    """A mark bid awaiting the bidder's partner's confirmation (plunge) before it goes live.

    The proposal that created this is already a public ``BidPlaced`` event on the log; this is
    just in-memory state tracking where the auction is paused, not a hidden channel.
    """

    bidder: Seat
    contract: str
    marks: int


@dataclass(frozen=True, slots=True)
class HandState:
    """One hand: the deal, its auction, and the tricks played under the winning contract."""

    dealer: Seat
    hands: Mapping[Seat, tuple[Domino, ...]] = field(default_factory=dict)
    bids: tuple[Bid, ...] = ()
    pending_bid: PendingBid | None = None
    #: Proposals a partner has turned down, oldest first. They are not bids and change nothing about
    #: the auction, but the table heard them, and a bidder must be able to remember being refused.
    declined_bids: tuple[PendingBid, ...] = ()
    declarer: Seat | None = None
    contract: str | None = None
    trump: Trump = None
    completed_tricks: tuple[Trick, ...] = ()
    current_trick: Trick = Trick()


@dataclass(frozen=True, slots=True)
class FinishedHand:
    """A hand that has been played out and scored, for showing how it ended.

    Everything here was public at the table. There is no ``hands`` field, so tiles
    that were never played (left over when it ended early, or held by nello's sitting-out partner)
    are not here to be shown by mistake.
    """

    dealer: Seat
    bids: tuple[Bid, ...]
    declarer: Seat
    contract: str
    trump: Trump
    tricks: tuple[Trick, ...]
    marks_won: Mapping[Team, int]


@dataclass(frozen=True, slots=True)
class GameState:
    """Full server-side state, including every hand. Never sent to a client as-is - see
    :func:`tricksy.games.texas42.projection.project`."""

    game_id: GameId
    config: HouseRules
    players: Mapping[Seat, PlayerId]
    phase: Phase = Phase.BIDDING
    marks: Mapping[Team, int] = field(default_factory=dict)
    hand: HandState | None = None
    to_act: Seat | None = None
    #: The hand before this one. The move that ends a hand also deals the next, so without this
    #: nobody would ever see a hand's last tile or its result.
    last_hand: FinishedHand | None = None
