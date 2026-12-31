"""DynamoDB event log + materialized state (DESIGN.md §4.1, Phases 1 and 2).

``codecs`` has each game's translation of its dataclasses to and from the plain attribute maps the
storage layer persists. ``replay`` rebuilds a game's state from its log. ``repository`` writes
games to DynamoDB - ``start_game``, ``get_state`` and ``append`` - with optimistic concurrency via
``STATE.version`` and idempotency via ``REQUEST#`` markers.

Phase 2 adds the two things the API needs underneath it: ``lobby`` covers a game's life from
creation until the deal, and ``accounts`` covers players, passwords and bearer tokens.
"""

from __future__ import annotations

from .accounts import (
    ContactChannel,
    Device,
    Player,
    authenticate,
    create_player,
    get_player,
    hash_token,
    issue_token,
    list_tokens,
    player_for_token,
    revoke_token,
)
from .errors import (
    AlreadySeated,
    GameAlreadyExists,
    GameAlreadyStarted,
    GameNotFound,
    GameNotJoinable,
    InvalidCredentials,
    InvalidToken,
    SeatTaken,
    StorageError,
    UsernameTaken,
    VersionConflict,
)
from .lobby import (
    GamesPage,
    GameSummary,
    Lobby,
    SeatAssignment,
    create_pending_game,
    get_lobby,
    join_seat,
    list_games_for_player,
    new_game_code,
    page_of_games,
)
from .replay import replay
from .repository import GameStatus, StoredGame, append, get_state, start_game

__all__ = [
    "AlreadySeated",
    "ContactChannel",
    "Device",
    "GameAlreadyExists",
    "GameAlreadyStarted",
    "GameNotFound",
    "GameNotJoinable",
    "GameStatus",
    "GameSummary",
    "GamesPage",
    "InvalidCredentials",
    "InvalidToken",
    "Lobby",
    "Player",
    "SeatAssignment",
    "SeatTaken",
    "StorageError",
    "StoredGame",
    "UsernameTaken",
    "VersionConflict",
    "append",
    "authenticate",
    "create_pending_game",
    "create_player",
    "get_lobby",
    "get_player",
    "get_state",
    "hash_token",
    "issue_token",
    "join_seat",
    "list_games_for_player",
    "list_tokens",
    "new_game_code",
    "page_of_games",
    "player_for_token",
    "replay",
    "revoke_token",
    "start_game",
]
