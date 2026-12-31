"""Taking a bot's turn over the real API, against moto."""

from __future__ import annotations

from contextlib import ExitStack
from random import Random
from typing import Any

import pytest
from fastapi.testclient import TestClient
from mypy_boto3_dynamodb.service_resource import Table

from tricksy.cli.api import ApiClient, ApiError
from tricksy.runner.poll import play_waiting, poll
from tricksy.runner.session import signed_in
from tricksy.runner.turns import play_turns
from tricksy.storage.bots import list_bots

from ..api._helpers import Client, submit
from ._helpers import play_with_bots, table_of_bots


@pytest.mark.parametrize(
    ("rules", "move"),
    [
        ({"marks_to_win": 1}, 0),
        # The last bid on offer is all thirteen tricks, which loses the game in one hand, as long as
        # no partner can make up for it with a nil.
        ({"kind": "spades", "points_to_win": 100, "losing_score": -100, "nil": False}, -1),
    ],
    ids=["texas42", "spades"],
)
def test_one_person_and_three_bots_finish_a_game(
    alice: Client, http: TestClient, table: Table, rules: dict[str, Any], move: int
) -> None:
    game_id = table_of_bots(alice, **rules)
    with ExitStack() as sessions:
        clients = {
            bot.player_id: sessions.enter_context(signed_in(table, bot.player_id, http))
            for bot in list_bots(table)
        }

        def let_bots_play() -> None:
            while play_waiting(clients):
                pass

        play_with_bots(alice, game_id, let_bots_play, move)


def test_polling_once_stops_when_only_a_person_can_move(
    alice: Client, http: TestClient, table: Table
) -> None:
    waiting = [table_of_bots(alice), table_of_bots(alice)]
    poll(table, http, once=True)
    assert all(alice.view(game_id)["view"]["legal_moves"] for game_id in waiting)


class _LateReader(ApiClient):
    """A second run that read the game before the first one moved."""

    def __init__(self, inner: ApiClient, game: dict[str, Any]) -> None:
        self._inner, self._stale = inner, [game]

    def request(self, method: str, path: str, **kwargs: Any) -> Any:
        if method == "GET" and self._stale:
            return self._stale.pop()
        return self._inner.request(method, path, **kwargs)


def test_a_second_run_never_makes_a_second_move(
    alice: Client, http: TestClient, table: Table, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every bot turn is run again from the position it started at. Play goes on until that has
    included a bot winning a trick and leading the next, when a second move would be legal."""
    # A deal and choices that get there soon. Left to chance it can take a whole game.
    monkeypatch.setattr("tricksy.api.app.Random", lambda: Random(5))
    monkeypatch.setattr("tricksy.runner.turns.Random", lambda _: Random(5))
    game_id = table_of_bots(alice)
    led_again = False
    while not led_again:
        game = alice.view(game_id)
        if game["view"]["legal_moves"]:
            submit(alice, game_id, game["view"]["legal_moves"][0])
            continue
        to_act = game["view"]["to_act"]
        bot = next(seat["player_id"] for seat in game["seats"] if seat["seat"] == to_act)
        with signed_in(table, bot, http) as client:
            before = client.request("GET", f"/games/{game_id}")
            led_again = play_turns(client, game_id, bot) > 1 and _is_playing(before)
            after = client.request("GET", f"/games/{game_id}")
            play_turns(_LateReader(client, before), game_id, bot)
            assert client.request("GET", f"/games/{game_id}") == after


def _is_playing(game: dict[str, Any]) -> bool:
    return bool(game["view"]["phase"] == "PLAYING")


class _Refuses(ApiClient):
    """A server that will not take the move. ``versions`` are what it says on each read."""

    def __init__(self, game: dict[str, Any], code: str, versions: list[int]) -> None:
        self._game, self._code, self._versions = game, code, versions
        self.posts = 0

    def request(self, method: str, path: str, **kwargs: Any) -> Any:
        if method == "POST":
            self.posts += 1
            raise ApiError(400, self._code, "no")
        version = self._versions.pop(0)
        overtaken = version != self._game["version"]
        view = {**self._game["view"], "legal_moves": []} if overtaken else self._game["view"]
        return {**self._game, "version": version, "view": view}


@pytest.fixture
def bots_turn(alice: Client, http: TestClient, table: Table) -> dict[str, Any]:
    """A game as the bot who is to act sees it."""
    game = alice.view(table_of_bots(alice))
    bot = next(s for s in game["seats"] if s["seat"] == game["view"]["to_act"])
    with signed_in(table, bot["player_id"], http) as client:
        seen: dict[str, Any] = client.request("GET", f"/games/{game['game_id']}")
        return seen


def test_a_run_that_was_overtaken_looks_again(bots_turn: dict[str, Any]) -> None:
    version = bots_turn["version"]
    client = _Refuses(bots_turn, "OUT_OF_TURN", [version, version + 1])
    assert play_turns(client, "g", "p") == 0
    assert client.posts == 1


@pytest.mark.parametrize("code", ["ILLEGAL_MOVE", "UNKNOWN"])
def test_a_move_the_server_really_refuses_is_an_error(bots_turn: dict[str, Any], code: str) -> None:
    client = _Refuses(bots_turn, code, [bots_turn["version"]] * 2)
    with pytest.raises(ApiError):
        play_turns(client, "g", "p")
    assert client.posts == 1
