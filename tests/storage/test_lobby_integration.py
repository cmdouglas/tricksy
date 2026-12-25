"""What the lobby promises that only a real DynamoDB Local can prove, the integration counterpart of
``test_lobby.py``'s moto-backed suite: a seat claim under real concurrency, and the ``OpenGames``
GSI (ROADMAP.md 2.7.3). A GSI is eventually consistent - a table
created a moment ago may not appear in the very next query - and moto, being strongly consistent,
can never reproduce that (DESIGN.md §4.1). So this is the one guarantee that needs polling rather
than an immediate assertion, and the one guarantee moto alone can't establish.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

import pytest
from mypy_boto3_dynamodb.service_resource import Table

from tricksy.games.texas42.house_rules import HouseRules
from tricksy.games.texas42.state import Seat
from tricksy.storage.errors import AlreadySeated
from tricksy.storage.lobby import create_pending_game, get_lobby, join_seat, list_open_games

pytestmark = pytest.mark.integration


def _wait_until(
    predicate: Callable[[], bool], *, timeout: float = 15.0, interval: float = 0.2
) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(interval)
    return False


def test_a_newly_created_public_game_eventually_appears_in_the_open_index(
    real_table: Table,
) -> None:
    create_pending_game(real_table, "g1", "north", "north", Seat.NORTH, HouseRules())

    appeared = _wait_until(
        lambda: any(lobby.game_id == "g1" for lobby in list_open_games(real_table))
    )

    assert appeared, "g1 never appeared in the OpenGames index"


def test_one_player_joining_two_seats_at_once_gets_one(real_table: Table) -> None:
    """Both requests can find the player unseated, and each seat really is free, so only a condition
    on the player themselves stops them being dealt two hands."""
    for attempt in range(5):
        game_id = f"g-{attempt}"
        create_pending_game(real_table, game_id, "north", "north", Seat.NORTH, HouseRules())

        def join(seat: Seat, game_id: str = game_id) -> bool:
            try:
                join_seat(real_table, game_id, "p", "p", seat)
            except AlreadySeated:
                return False
            return True

        with ThreadPoolExecutor(2) as pool:
            joined = list(pool.map(join, (Seat.EAST, Seat.SOUTH)))

        assert sorted(joined) == [False, True]
        assert len(get_lobby(real_table, game_id).seats) == 2
