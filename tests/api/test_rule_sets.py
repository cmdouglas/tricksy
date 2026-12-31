"""Saved house-rule sets over HTTP (ROADMAP.md 2.7.1, 2.7.4, DESIGN.md §5.1, §6)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from mypy_boto3_dynamodb.service_resource import Table

from tricksy.games.texas42 import GAME_KIND
from tricksy.storage.codecs import CODECS

from ._helpers import Client


def test_saving_a_set_returns_it(alice: Client) -> None:
    response = alice.post(
        "/players/me/rule-sets",
        {"name": "Thursday nights", "house_rules": {"marks_to_win": 5}},
    )

    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "Thursday nights"
    assert body["house_rules"]["marks_to_win"] == 5
    assert "rule_set_id" in body


def test_an_incoherent_set_is_a_400_not_a_422(alice: Client) -> None:
    """A well-formed body the domain rejects on its own terms - the same distinction
    ``parse_house_rules`` draws for game creation (DESIGN.md §5.1)."""
    response = alice.post(
        "/players/me/rule-sets",
        {
            "name": "bad",
            "house_rules": {
                "enabled_contracts": ["standard", "plunge"],
                "contract_options": {"plunge": {"minimum_doubles": 8}},
            },
        },
    )

    assert response.status_code == 400


def test_list_shows_the_prebuilt_sets_and_only_my_own(alice: Client, bob: Client) -> None:
    alice.post("/players/me/rule-sets", {"name": "alice's", "house_rules": {}})
    bob.post("/players/me/rule-sets", {"name": "bob's", "house_rules": {}})

    body = alice.get("/players/me/rule-sets").json()

    listed = [(rs["name"], rs["prebuilt"]) for rs in body["rule_sets"]]
    assert listed == [("Default", True), ("Tournament", True), ("alice's", False)]


def test_get_round_trips_a_saved_set(alice: Client) -> None:
    created = alice.post(
        "/players/me/rule-sets", {"name": "mine", "house_rules": {"marks_to_win": 3}}
    ).json()

    fetched = alice.get(f"/players/me/rule-sets/{created['rule_set_id']}")

    assert fetched.status_code == 200
    assert fetched.json() == created


def test_getting_an_unknown_id_is_404(alice: Client) -> None:
    response = alice.get("/players/me/rule-sets/does-not-exist")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "RULE_SET_NOT_FOUND"


def test_one_player_cannot_read_anothers_set(alice: Client, bob: Client) -> None:
    """A foreign id is simply not found - access control needs no check of its own, since sets
    live under the owning player's own partition (DESIGN.md §5.1)."""
    created = alice.post("/players/me/rule-sets", {"name": "alice's", "house_rules": {}}).json()

    response = bob.get(f"/players/me/rule-sets/{created['rule_set_id']}")

    assert response.status_code == 404


def test_update_replaces_name_and_rules(alice: Client) -> None:
    created = alice.post(
        "/players/me/rule-sets", {"name": "old", "house_rules": {"marks_to_win": 7}}
    ).json()

    response = alice.http.put(
        f"/players/me/rule-sets/{created['rule_set_id']}",
        json={"name": "new", "house_rules": {"marks_to_win": 4}},
        headers=alice.auth,
    )

    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "new"
    assert body["house_rules"]["marks_to_win"] == 4
    assert body["rule_set_id"] == created["rule_set_id"]


def test_updating_someone_elses_set_is_404(alice: Client, bob: Client) -> None:
    created = alice.post("/players/me/rule-sets", {"name": "alice's", "house_rules": {}}).json()

    response = bob.http.put(
        f"/players/me/rule-sets/{created['rule_set_id']}",
        json={"name": "hijacked", "house_rules": {}},
        headers=bob.auth,
    )

    assert response.status_code == 404


def test_deleting_removes_it_from_the_list(alice: Client) -> None:
    created = alice.post("/players/me/rule-sets", {"name": "temp", "house_rules": {}}).json()

    response = alice.http.delete(
        f"/players/me/rule-sets/{created['rule_set_id']}", headers=alice.auth
    )

    assert response.status_code == 204
    left = alice.get("/players/me/rule-sets").json()["rule_sets"]
    assert all(rule_set["prebuilt"] for rule_set in left)


def test_a_game_can_be_created_from_a_saved_set(alice: Client) -> None:
    rule_set = alice.post(
        "/players/me/rule-sets", {"name": "short game", "house_rules": {"marks_to_win": 2}}
    ).json()

    response = alice.post("/games", {"seat": 0, "rule_set_id": rule_set["rule_set_id"]})

    assert response.status_code == 201
    assert response.json()["house_rules"]["marks_to_win"] == 2


def test_editing_a_set_after_the_fact_does_not_change_games_created_from_it(alice: Client) -> None:
    """The snapshot guarantee (DESIGN.md §5.1): applying a set copies it, so a table created from
    one is immune to later edits."""
    rule_set = alice.post(
        "/players/me/rule-sets", {"name": "snapshot", "house_rules": {"marks_to_win": 7}}
    ).json()
    game_id = alice.post("/games", {"seat": 0, "rule_set_id": rule_set["rule_set_id"]}).json()[
        "game_id"
    ]

    alice.http.put(
        f"/players/me/rule-sets/{rule_set['rule_set_id']}",
        json={"name": "snapshot", "house_rules": {"marks_to_win": 3}},
        headers=alice.auth,
    )

    assert alice.view(game_id)["house_rules"]["marks_to_win"] == 7


def test_a_rule_set_reports_the_game_it_is_for(alice: Client) -> None:
    created = alice.post("/players/me/rule-sets", {"name": "x", "house_rules": {}}).json()

    assert created["kind"] == "texas42"
    assert alice.get(f"/players/me/rule-sets/{created['rule_set_id']}").json()["kind"] == "texas42"


def test_a_rule_set_for_another_game_is_refused_at_game_creation(
    alice: Client, table: Table, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With one registered game this cannot happen through the API, so the item is doctored
    directly. The check still has to exist: it is the only place a stored rule set meets a table
    (DESIGN.md §11)."""
    monkeypatch.setitem(CODECS, "spades", CODECS[GAME_KIND])  # written as 42 is, to be readable
    created = alice.post("/players/me/rule-sets", {"name": "x", "house_rules": {}}).json()
    table.update_item(
        Key={"PK": f"PLAYER#{alice.player_id}", "SK": f"RULESET#{created['rule_set_id']}"},
        UpdateExpression="SET #k = :spades",
        ExpressionAttributeNames={"#k": "kind"},
        ExpressionAttributeValues={":spades": "spades"},
    )

    response = alice.post("/games", {"seat": 0, "rule_set_id": created["rule_set_id"]})

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_REQUEST"


def test_a_foreign_rule_set_id_at_game_creation_is_404(alice: Client) -> None:
    response = alice.post("/games", {"seat": 0, "rule_set_id": "does-not-exist"})

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "RULE_SET_NOT_FOUND"


def test_supplying_both_house_rules_and_rule_set_id_is_400(alice: Client) -> None:
    rule_set = alice.post("/players/me/rule-sets", {"name": "x", "house_rules": {}}).json()

    response = alice.post(
        "/games",
        {"seat": 0, "rule_set_id": rule_set["rule_set_id"], "house_rules": {"marks_to_win": 5}},
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_REQUEST"


def test_rule_set_endpoints_require_authentication(client: TestClient) -> None:
    assert client.get("/players/me/rule-sets").status_code == 401
    assert client.get("/house-rules").status_code == 401
    assert (
        client.post("/players/me/rule-sets", json={"name": "x", "house_rules": {}}).status_code
        == 401
    )


def test_a_bad_option_is_a_400_even_where_another_contract_compares_with_it(alice: Client) -> None:
    """Plunge is checked against splash, and used to assume that splash's own terms were sound."""
    response = alice.post(
        "/players/me/rule-sets",
        {
            "name": "bad",
            "house_rules": {
                "enabled_contracts": ["standard", "plunge", "splash"],
                "contract_options": {"splash": {"minimum_doubles": "three"}},
            },
        },
    )

    assert response.status_code == 400


def test_a_table_can_play_a_prebuilt_set(alice: Client) -> None:
    plain = alice.post("/games", {"seat": 0}).json()
    default = alice.post("/games", {"seat": 0, "rule_set_id": "default"}).json()
    tournament = alice.post("/games", {"seat": 0, "rule_set_id": "tournament"}).json()

    assert default["house_rules"] == plain["house_rules"]
    assert tournament["house_rules"] == {
        "enabled_contracts": ["standard"],
        "contract_options": {},
        "doubles_are_own_suit": False,
        "allow_declared_lead": "never",
        "marks_to_win": 7,
    }


@pytest.mark.parametrize("rule_set_id", ["default", "tournament"])
def test_nobody_can_change_or_delete_a_prebuilt_set(alice: Client, rule_set_id: str) -> None:
    path = f"/players/me/rule-sets/{rule_set_id}"
    before = alice.get(path).json()

    responses = [
        alice.http.put(path, json={"name": "mine", "house_rules": {}}, headers=alice.auth),
        alice.http.delete(path, headers=alice.auth),
    ]

    for response in responses:
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "RULE_SET_READ_ONLY"
    assert alice.get(path).json() == before


def test_house_rules_says_what_a_set_may_contain(alice: Client) -> None:
    choices = alice.get("/house-rules").json()
    contracts = {contract["name"]: contract for contract in choices["contracts"]}

    assert [name for name, contract in contracts.items() if contract["required"]] == ["standard"]
    assert contracts["plunge"]["options"] == {
        "minimum_doubles": {"default": 4, "minimum": 0, "maximum": 7},
        "minimum_marks": {"default": 4, "minimum": 1, "maximum": 7},
    }

    def save(**house_rules: object) -> int:
        body = {"name": "x", "house_rules": house_rules}
        return alice.post("/players/me/rule-sets", body).status_code

    # What it says is what saving allows.
    most = choices["most_marks_to_win"]
    assert save(marks_to_win=most) == 201
    assert save(marks_to_win=most + 1) == 422
    for name, contract in contracts.items():
        for key, limits in contract["options"].items():
            for value, status in (
                (limits["minimum"], 201),
                (limits["maximum"], 201),
                (limits["minimum"] - 1, 400),
                (limits["maximum"] + 1, 400),
            ):
                options = {name: {key: value}}
                assert (
                    save(enabled_contracts=["standard", name], contract_options=options) == status
                )


@pytest.mark.parametrize("path", ["/games", "/players/me/rule-sets"])
def test_malformed_house_rules_say_which_field_is_wrong(alice: Client, path: str) -> None:
    body = {"house_rules": {"marks_to_win": 0}} | ({} if path == "/games" else {"name": "x"})

    response = alice.post(path, body)

    assert response.status_code == 422
    assert [error["loc"] for error in response.json()["detail"]] == [
        ["body", "house_rules", "marks_to_win"]
    ]
