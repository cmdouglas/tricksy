"""Adding bots to a table over HTTP (ROADMAP.md 6.6, DESIGN.md §13.4)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response
from mypy_boto3_dynamodb.service_resource import Table

from tricksy.api import app as app_module
from tricksy.storage.bots import BOT_USERNAMES, create_bots
from tricksy.storage.lobby import get_lobby, join_seat

from ._helpers import Client, seated_game


@pytest.fixture(autouse=True)
def _bots(table: Table) -> None:
    create_bots(table)


def _add_bot(player: Client, game_id: str, seat: int) -> Response:
    return player.post(f"/games/{game_id}/bots", {"seat": seat})


def _error(response: Response) -> tuple[int, str]:
    return response.status_code, response.json()["error"]["code"]


@pytest.mark.parametrize("visibility", ["public", "invite_only"])
def test_one_person_and_three_bots_make_a_game(alice: Client, visibility: str) -> None:
    game_id = alice.create_game(seat=0, visibility=visibility)

    for seat in (1, 2):
        response = _add_bot(alice, game_id, seat)
        assert response.status_code == 201, response.text
        assert response.json()["status"] == "WAITING"
    dealt = _add_bot(alice, game_id, 3).json()

    assert dealt["status"] == "ACTIVE"
    assert dealt["view"]["seat"] == 0
    assert [seat["is_bot"] for seat in dealt["seats"]] == [False, True, True, True]
    assert {seat["username"] for seat in dealt["seats"][1:]} == set(BOT_USERNAMES)
    assert alice.list_invites(game_id).json()["invites"] == []


def test_the_same_bots_can_play_at_many_tables(alice: Client) -> None:
    for _ in range(2):
        game_id = alice.create_game(seat=0)
        assert _add_bot(alice, game_id, 1).status_code == 201


def test_a_table_can_refuse_bots(alice: Client) -> None:
    game = alice.post("/games", {"seat": 0, "allow_bots": False}).json()

    assert game["allow_bots"] is False
    assert _error(_add_bot(alice, game["game_id"], 1)) == (403, "BOTS_NOT_ALLOWED")


def test_only_somebody_at_the_table_may_add_one(
    alice: Client, bob: Client, client: TestClient
) -> None:
    game_id = alice.create_game(seat=0)

    assert _error(_add_bot(bob, game_id, 1)) == (403, "NOT_A_PLAYER")
    assert client.post(f"/games/{game_id}/bots", json={"seat": 1}).status_code == 401


def test_a_taken_seat_leaves_no_invite_behind(alice: Client) -> None:
    game_id = alice.create_game(seat=0, visibility="invite_only")

    assert _error(_add_bot(alice, game_id, 0)) == (409, "SEAT_TAKEN")
    assert alice.list_invites(game_id).json()["invites"] == []


def test_a_game_already_under_way_takes_no_bots(
    alice: Client, bob: Client, carol: Client, dave: Client
) -> None:
    game_id = seated_game([alice, bob, carol, dave])
    assert _error(_add_bot(alice, game_id, 1)) == (409, "GAME_NOT_JOINABLE")


def test_no_bots_to_be_had(alice: Client, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(app_module, "list_bots", lambda table: ())
    assert _error(_add_bot(alice, alice.create_game(seat=0), 1)) == (409, "NO_BOT_AVAILABLE")


def test_two_people_adding_a_bot_at_once_get_different_ones(
    alice: Client, table: Table, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The other request lands after this one has picked its bot and before it claims the seat."""
    game_id = alice.create_game(seat=0)
    first = create_bots(table)[0]

    def beaten_to_it(*args: object, **kwargs: object) -> object:
        monkeypatch.setattr(app_module, "join_seat", join_seat)
        join_seat(table, game_id, first.player_id, first.username, 2, is_bot=True)
        return join_seat(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(app_module, "join_seat", beaten_to_it)
    assert _add_bot(alice, game_id, 1).status_code == 201

    seats = get_lobby(table, game_id).seats
    assert seats[2].username == BOT_USERNAMES[0]
    assert seats[1].username == BOT_USERNAMES[1]


def test_a_bot_cannot_be_invited_by_name(alice: Client) -> None:
    game_id = alice.create_game(seat=0)
    assert _error(alice.invite(game_id, BOT_USERNAMES[0])) == (400, "INVALID_REQUEST")


def test_people_are_not_bots(alice: Client) -> None:
    assert alice.get("/players/me").json()["is_bot"] is False
