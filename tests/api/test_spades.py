"""Spades over HTTP, and what a client says to get it rather than 42 (ROADMAP.md 9.3)."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any

import pytest
from mypy_boto3_dynamodb.service_resource import Table

from tricksy.games.spades.cards import DECKS
from tricksy.storage.bots import create_bots

from ._helpers import Client, play_until, seated_game, submit, whose_turn

#: Over in two hands, if they are bid as :func:`two_hands` does.
SHORT = {"kind": "spades", "points_to_win": 100, "losing_score": -100}

_CARDS = {str(card) for deck in DECKS.values() for card in deck}


@pytest.fixture
def players(alice: Client, bob: Client, carol: Client, dave: Client) -> list[Client]:
    return [alice, bob, carol, dave]


def two_hands() -> Callable[[list[dict[str, Any]]], dict[str, Any]]:
    """What to choose from the moves on offer: bids of three, which leave the sides apart and
    neither near the end, then of thirteen, which nobody can make and which ruin both."""
    bids = iter([3] * 4 + [13] * 4)

    def choose(moves: list[dict[str, Any]]) -> dict[str, Any]:
        # Which includes looking at a hand that is hidden.
        if moves[0]["kind"] != "BID":
            return moves[0]
        tricks = next(bids)
        return next(move for move in moves if move["tricks"] == tricks)

    return choose


def _strings(value: Any) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict | list):
        for item in value.values() if isinstance(value, dict) else value:
            yield from _strings(item)


def _cards_in(value: Any) -> list[str]:
    return [text for text in _strings(value) if text in _CARDS]


def test_a_whole_game_shows_nobody_a_card_they_should_not_see(players: list[Client]) -> None:
    """Invariant 5 at the wire, as ``test_moves.py`` has it for 42. Everybody may bid blind nil on
    the first hand, so nobody's own hand may be sent to them until they look."""
    game = seated_game(players, **SHORT, blind_nil_behind=0)
    hands_seen = 0
    hidden: set[str] = set()

    def check(player: Client, body: dict[str, Any]) -> None:
        nonlocal hands_seen
        view = body["view"]
        last_hand = view.pop("last_hand")  # the same 52 cards, played face up in the hand before
        if last_hand is not None:
            assert len(_cards_in(last_hand["completed_tricks"])) == 52
            assert len(_cards_in(last_hand)) == 52
            hands_seen += 1
        public = _cards_in(view["current_trick"]) + _cards_in(view["completed_tricks"])
        assert set(_cards_in(body)) <= {*(view["hand"] or ()), *public}
        if view["hand_is_hidden"]:
            assert not _cards_in(body)
            hidden.add(player.username)

    def everybody_checks(mover: Client, body: dict[str, Any]) -> None:
        check(mover, body)
        if not body["view"]["current_trick"] or not body["view"]["current_trick"]["plays"]:
            for player in players:
                check(player, player.view(game))
            if body["status"] != "COMPLETE":
                # Not for every view: it reads the whole log, which soon makes for a slow test.
                refused = mover.get(f"/games/{game}/review").json()
                assert refused["error"]["code"] == "GAME_NOT_OVER"
                assert not _cards_in(refused)

    # Before anything happens too: the first move is the first bidder looking at their hand.
    for player in players:
        check(player, player.view(game))
    assert len(hidden) == 4
    body = play_until(players, game, choose=two_hands(), on_response=everybody_checks)

    assert body["kind"] == "spades"
    assert body["status"] == "COMPLETE"
    assert hands_seen > 4

    review = players[1].get(f"/games/{game}/review").json()
    assert review["kind"] == "spades"
    assert [len(set(_cards_in(hand["hands"]))) for hand in review["hands"]] == [52, 52]

    (entry,) = players[0].get("/players/me/games/finished").json()["games"]
    points = {side: score["points"] for side, score in body["view"]["scores"].items()}
    assert (entry["kind"], entry["scores"]) == ("spades", points)


def test_a_projected_legal_move_is_a_valid_request_body_verbatim(players: list[Client]) -> None:
    game = seated_game(players, **SHORT)
    for _ in range(5):  # the four bids, and a card
        player, view = whose_turn(players, game)
        other = next(p for p in players if p is not player)
        for move in view["legal_moves"]:
            response = other.post(f"/games/{game}/moves", move)
            assert response.json()["error"]["code"] == "OUT_OF_TURN", move
        assert submit(player, game, view["legal_moves"][0]).status_code == 200


@pytest.mark.parametrize(
    ("move", "status"),
    [
        ({"kind": "BID", "tricks": 14}, 422),
        ({"kind": "BID", "points": 30}, 422),
        ({"kind": "PASS"}, 422),
        ({"kind": "PLAY_DOMINO", "domino": "6-6"}, 422),
        ({"kind": "PLAY_CARD", "card": "ZZ"}, 400),
        ({"kind": "PLAY_CARD", "card": "QS"}, 400),
        ({"kind": "BID", "tricks": 0}, 400),
    ],
    ids=str,
)
def test_a_move_no_game_like_this_allows(
    players: list[Client], move: dict[str, Any], status: int
) -> None:
    game = seated_game(players, **SHORT, nil=False)
    player, _ = whose_turn(players, game)

    assert player.post(f"/games/{game}/moves", move).status_code == status


def test_a_blind_nil_is_bid_on_a_hand_that_has_not_been_sent(players: list[Client]) -> None:
    game = seated_game(players, **SHORT, blind_nil_behind=0)
    player, view = whose_turn(players, game)
    assert (view["hand"], view["hand_is_hidden"]) == (None, True)
    look, blind_nil = view["legal_moves"]
    assert player.post(f"/games/{game}/moves", {"kind": "BID", "tricks": 3}).status_code == 400

    view = submit(player, game, blind_nil).json()["view"]
    assert view["bids"] == [{"seat": view["seat"], "tricks": 0, "blind": True}]
    assert (len(view["hand"]), view["hand_is_hidden"]) == (13, False)

    player, _ = whose_turn(players, game)
    view = submit(player, game, look).json()["view"]
    assert (len(view["hand"]), len(view["legal_moves"])) == (13, 14)
    assert player.post(f"/games/{game}/moves", blind_nil).status_code == 400


def test_a_move_of_spades_is_no_move_of_42(players: list[Client]) -> None:
    game = seated_game(players)
    player, _ = whose_turn(players, game)

    response = player.post(f"/games/{game}/moves", {"kind": "PLAY_CARD", "card": "QS"})

    assert response.status_code == 422


def test_house_rules_says_what_a_set_may_contain(alice: Client) -> None:
    choices = alice.get("/house-rules?kind=spades").json()
    assert choices["decks"] == ["standard", "jokers", "jokers_and_deuces"]

    def save(**house_rules: object) -> int:
        body = {"kind": "spades", "name": "x", "house_rules": house_rules}
        return alice.post("/players/me/rule-sets", body).status_code

    assert save() == 201
    assert {save(deck=deck) for deck in choices["decks"]} == {201}
    assert save(deck="pinochle") == 422
    for name, number in choices["numbers"].items():
        for value, status in (
            (number["default"], 201),
            (number["minimum"], 201),
            (number["maximum"], 201),
            (number["minimum"] - 1, 400),
            (number["maximum"] + 1, 400),
        ):
            assert save(**{name: value}) == status, (name, value)


def test_a_saved_set_stays_spades_and_starts_a_table(alice: Client) -> None:
    body = {"kind": "spades", "name": "Fridays", "house_rules": {"points_to_win": 300}}
    created = alice.post("/players/me/rule-sets", body).json()
    path = f"/players/me/rule-sets/{created['rule_set_id']}"

    def replace(body: dict[str, Any]) -> Any:
        return alice.http.put(path, json=body, headers=alice.auth)

    changed = replace({"name": "Fridays", "house_rules": {"deck": "jokers"}})
    assert (changed.status_code, changed.json()["kind"]) == (200, "spades")
    assert replace({"name": "x", "house_rules": {"marks_to_win": 7}}).status_code == 422
    assert replace({"kind": "texas42", "name": "x"}).status_code == 422
    assert alice.get(path).json() == changed.json()

    game = alice.post("/games", {"kind": "spades", "rule_set_id": created["rule_set_id"]}).json()
    assert game["kind"] == "spades"
    assert game["house_rules"] == changed.json()["house_rules"]


def test_open_tables_are_listed_for_one_game_at_a_time(alice: Client, bob: Client) -> None:
    tables = {kind: alice.create_game(kind=kind) for kind in ("texas42", "spades")}

    def listed(query: str = "") -> list[str]:
        return [game["game_id"] for game in bob.get(f"/games/open{query}").json()["games"]]

    assert listed() == listed("?kind=texas42") == [tables["texas42"]]
    assert listed("?kind=spades") == [tables["spades"]]


def test_one_player_can_be_in_both_games_at_once(alice: Client) -> None:
    tables = {alice.create_game(kind=kind): kind for kind in ("texas42", "spades")}

    games = alice.get("/players/me/games").json()["games"]

    assert {game["game_id"]: game["kind"] for game in games} == tables


def test_a_table_takes_bots(alice: Client, table: Table) -> None:
    create_bots(table)
    game_id = alice.create_game(kind="spades")
    response = alice.post(f"/games/{game_id}/bots", {"seat": 1})
    assert response.status_code == 201
    assert response.json()["seats"][1]["is_bot"] is True


def test_a_game_without_a_bot_of_its_own_takes_none_even_if_asked_to(
    alice: Client, table: Table, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("tricksy.api.app.BOTS", {})
    create_bots(table)
    game = alice.post("/games", {"kind": "spades", "allow_bots": True}).json()

    assert game["allow_bots"] is False
    response = alice.post(f"/games/{game['game_id']}/bots", {"seat": 1})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "BOTS_NOT_ALLOWED"


def test_a_game_there_is_not(alice: Client) -> None:
    for response in (
        alice.get("/house-rules?kind=bridge"),
        alice.get("/games/open?kind=bridge"),
        alice.post("/games", {"kind": "bridge"}),
        alice.post("/players/me/rule-sets", {"kind": "bridge", "name": "x"}),
    ):
        assert response.status_code == 422
        (error,) = response.json()["detail"]
        assert error["loc"][-1] == "kind"
        assert error["msg"] == "Input should be 'texas42' or 'spades'"
