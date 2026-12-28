"""Table visibility and invites over HTTP (ROADMAP.md 2.7.2, 2.7.4, DESIGN.md §6.2)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from mypy_boto3_dynamodb.service_resource import Table

from tricksy.storage.bots import BOT_USERNAMES, create_bots

from ._helpers import Client, play_until, seated_game


def test_visibility_round_trips_and_defaults_to_public(alice: Client) -> None:
    default_game = alice.create_game(seat=0)
    assert alice.view(default_game)["visibility"] == "public"

    private_game = alice.create_game(seat=0, visibility="invite_only")
    assert alice.view(private_game)["visibility"] == "invite_only"


def test_a_stranger_can_read_a_public_waiting_table(alice: Client, bob: Client) -> None:
    """DESIGN.md §6.2: a public table still filling up needs no invite to look at."""
    game_id = alice.create_game(seat=0)

    response = bob.get(f"/games/{game_id}")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "WAITING"
    assert body["view"] is None


def test_a_stranger_cannot_read_an_invite_only_waiting_table(alice: Client, bob: Client) -> None:
    game_id = alice.create_game(seat=0, visibility="invite_only")

    response = bob.get(f"/games/{game_id}")

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "NOT_A_PLAYER"


def test_an_invitee_can_read_an_invite_only_table_with_no_view(alice: Client, bob: Client) -> None:
    game_id = alice.create_game(seat=0, visibility="invite_only")
    alice.invite(game_id, bob.username)

    response = bob.get(f"/games/{game_id}")

    assert response.status_code == 200
    assert response.json()["view"] is None


def test_a_non_player_still_cannot_read_a_dealt_game(
    alice: Client, bob: Client, carol: Client, dave: Client, client: TestClient
) -> None:
    """A public table stops being publicly readable once it's dealt (DESIGN.md §6.2's third row) -
    the pre-2.7.2 behaviour this locks in."""
    game_id = seated_game([alice, bob, carol, dave])
    eve = Client.register(client, "eve")

    response = eve.get(f"/games/{game_id}")

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "NOT_A_PLAYER"


def test_joining_an_invite_only_table_without_an_invite_is_403(alice: Client, bob: Client) -> None:
    game_id = alice.create_game(seat=0, visibility="invite_only")

    response = bob.join(game_id, 1)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "NOT_INVITED"


def test_joining_a_public_table_still_needs_no_invite(alice: Client, bob: Client) -> None:
    game_id = alice.create_game(seat=0)

    assert bob.join(game_id, 1).status_code == 200


def test_an_invite_appears_then_disappears_once_joined(alice: Client, bob: Client) -> None:
    game_id = alice.create_game(seat=0, visibility="invite_only")

    invite_response = alice.invite(game_id, bob.username)
    assert invite_response.status_code == 201
    assert [g["game_id"] for g in bob.my_invites()["games"]] == [game_id]

    assert bob.join(game_id, 1).status_code == 200

    assert bob.my_invites()["games"] == []


def test_an_invite_that_goes_unused_drops_off_once_the_table_fills(
    alice: Client, bob: Client, carol: Client, dave: Client, client: TestClient
) -> None:
    """ROADMAP.md 2.7.2: the enrichment drops any game no longer ``WAITING``, so a pending invite
    to a table that filled up without the invitee simply vanishes rather than dangling."""
    eve = Client.register(client, "eve")
    game_id = alice.create_game(seat=0, visibility="invite_only")
    alice.invite(game_id, bob.username)
    for username in (carol.username, dave.username, eve.username):
        alice.invite(game_id, username)
    carol.join(game_id, 1)
    dave.join(game_id, 2)
    eve.join(game_id, 3)

    assert bob.my_invites()["games"] == []


def test_a_seated_player_can_list_who_is_invited(alice: Client, bob: Client, carol: Client) -> None:
    game_id = alice.create_game(seat=0, visibility="invite_only")
    alice.invite(game_id, bob.username)

    response = alice.list_invites(game_id)

    assert response.status_code == 200
    invites = response.json()["invites"]
    assert [i["username"] for i in invites] == [bob.username]
    assert invites[0]["player_id"] == bob.player_id


def test_a_fresh_table_has_no_invites(alice: Client) -> None:
    game_id = alice.create_game(seat=0, visibility="invite_only")

    response = alice.list_invites(game_id)

    assert response.status_code == 200
    assert response.json()["invites"] == []


def test_an_invite_drops_off_the_game_list_once_joined(alice: Client, bob: Client) -> None:
    game_id = alice.create_game(seat=0, visibility="invite_only")
    alice.invite(game_id, bob.username)

    bob.join(game_id, 1)

    assert alice.list_invites(game_id).json()["invites"] == []


def test_a_non_seated_caller_cannot_list_invites(alice: Client, bob: Client) -> None:
    game_id = alice.create_game(seat=0, visibility="invite_only")

    response = bob.list_invites(game_id)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "NOT_A_PLAYER"


def test_listing_invites_for_an_unknown_game_is_404(alice: Client) -> None:
    response = alice.list_invites("NOPE12")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "GAME_NOT_FOUND"


def test_inviting_an_unknown_username_is_404(alice: Client) -> None:
    game_id = alice.create_game(seat=0, visibility="invite_only")

    response = alice.invite(game_id, "nobody-here")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "PLAYER_NOT_FOUND"


def test_inviting_an_already_seated_player_is_409(alice: Client, bob: Client) -> None:
    game_id = alice.create_game(seat=0, visibility="invite_only")
    alice.invite(game_id, bob.username)
    bob.join(game_id, 1)

    response = alice.invite(game_id, bob.username)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "ALREADY_SEATED"


def test_inviting_into_a_dealt_game_is_409(
    alice: Client, bob: Client, carol: Client, dave: Client, client: TestClient
) -> None:
    game_id = seated_game([alice, bob, carol, dave])
    eve = Client.register(client, "eve")

    response = alice.invite(game_id, eve.username)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "GAME_NOT_JOINABLE"


def test_a_non_seated_caller_cannot_invite(alice: Client, bob: Client, carol: Client) -> None:
    game_id = alice.create_game(seat=0, visibility="invite_only")

    response = bob.invite(game_id, carol.username)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "NOT_A_PLAYER"


def test_the_invitee_can_decline_their_own_invite(alice: Client, bob: Client) -> None:
    game_id = alice.create_game(seat=0, visibility="invite_only")
    alice.invite(game_id, bob.username)

    response = bob.decline_or_revoke_invite(game_id, bob.player_id)

    assert response.status_code == 204
    assert bob.my_invites()["games"] == []


def test_a_seated_player_can_revoke_someone_elses_invite(alice: Client, bob: Client) -> None:
    game_id = alice.create_game(seat=0, visibility="invite_only")
    alice.invite(game_id, bob.username)

    response = alice.decline_or_revoke_invite(game_id, bob.player_id)

    assert response.status_code == 204
    assert bob.my_invites()["games"] == []


def test_a_stranger_cannot_revoke_someone_elses_invite(
    alice: Client, bob: Client, carol: Client
) -> None:
    game_id = alice.create_game(seat=0, visibility="invite_only")
    alice.invite(game_id, bob.username)

    response = carol.decline_or_revoke_invite(game_id, bob.player_id)

    assert response.status_code == 403
    assert [g["game_id"] for g in bob.my_invites()["games"]] == [game_id]


def test_people_can_be_invited_as_the_table_is_made(
    alice: Client, bob: Client, carol: Client
) -> None:
    body = {"visibility": "invite_only", "invites": [bob.username.upper(), carol.username]}
    created = alice.post("/games", body)

    assert created.status_code == 201
    game_id = created.json()["game_id"]
    invited = alice.list_invites(game_id).json()["invites"]
    assert {i["username"] for i in invited} == {bob.username, carol.username}
    (invite,) = bob.my_invites()["games"]
    assert (invite["game_id"], invite["invited_by"]) == (game_id, alice.username)
    assert bob.join(game_id, 1).status_code == 200


def test_a_table_is_not_made_if_somebody_cannot_be_invited(alice: Client, table: Table) -> None:
    create_bots(table)
    for name, status in (("nobody", 404), (BOT_USERNAMES[0], 400), (alice.username, 400)):
        assert alice.post("/games", {"invites": [name]}).status_code == status
    assert alice.get("/players/me/games").json()["games"] == []


@pytest.mark.parametrize(
    ("asked", "expected"),
    [
        ({}, "public"),
        ({"visibility": "invite_only"}, "private"),
        ({"review_visibility": "private"}, "private"),
        ({"visibility": "invite_only", "review_visibility": "public"}, "public"),
    ],
)
def test_a_table_says_who_may_review_it(
    alice: Client, asked: dict[str, str], expected: str
) -> None:
    assert alice.post("/games", asked).json()["review_visibility"] == expected


def test_a_private_game_is_reviewed_only_by_its_players(
    alice: Client, bob: Client, carol: Client, dave: Client, client: TestClient
) -> None:
    players = [alice, bob, carol, dave]
    body = {"review_visibility": "private", "house_rules": {"marks_to_win": 1}}
    game_id = alice.post("/games", body).json()["game_id"]
    for seat, player in enumerate(players[1:], start=1):
        player.join(game_id, seat)
    play_until(players, game_id)

    assert [p.get(f"/games/{game_id}/review").status_code for p in players] == [200] * 4
    refused = Client.register(client, "stranger").get(f"/games/{game_id}/review")
    assert refused.status_code == 403
    assert refused.json()["error"]["code"] == "REVIEW_PRIVATE"


def test_players_are_found_by_how_their_name_starts(
    alice: Client, client: TestClient, table: Table
) -> None:
    create_bots(table)
    for name in ("Alan", "alastair", "albert", "zed"):
        Client.register(client, name)

    def search(text: str) -> list[str]:
        found = alice.get(f"/players?search={text}").json()["players"]
        return [player["username"] for player in found]

    assert search("AL") == ["Alan", "alastair", "albert"], "not alice, who is asking"
    assert search("ala") == ["Alan", "alastair"]
    assert search("ace") == [], "a bot is given a seat, not invited"
    assert alice.get("/players?search=a").status_code == 422
    assert client.get("/players?search=al").status_code == 401


def test_a_search_offers_only_a_few(alice: Client, client: TestClient) -> None:
    for i in range(10):
        Client.register(client, f"alx{i}")
    found = alice.get("/players?search=al").json()["players"]
    assert [player["username"] for player in found] == [f"alx{i}" for i in range(8)]
