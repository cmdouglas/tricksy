"""The Lambda entry point, fed by moto's real stream."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import boto3
import pytest
from fastapi.testclient import TestClient
from mypy_boto3_dynamodb.service_resource import Table

from tricksy.notifications.pump import poll as pump
from tricksy.runner import handler
from tricksy.runner.handler import lambda_handler, run_bots

from ..api._helpers import Client
from ._helpers import play_with_bots, table_of_bots


@pytest.fixture
def runners_table(table: Table) -> Iterator[tuple[Table, set[tuple[str, str]]]]:
    """The same table through a connection of the runner's own, noting every key it asks for."""
    touched: set[tuple[str, str]] = set()

    def note(params: dict[str, Any], model: Any, **_: Any) -> None:
        items = [next(iter(i.values())) for i in params.get("TransactItems", [])] or [params]
        for item in items:
            keys = item.get("Key") or item.get("Item") or {}
            values = item.get("ExpressionAttributeValues", {})
            pk = keys.get("PK") or values.get(":pk")
            touched.add((model.name, str(pk).split("#")[0]))

    own = boto3.resource("dynamodb", region_name="us-east-1").Table(table.name)
    own.meta.client.meta.events.register_first("before-parameter-build.dynamodb.*", note)
    yield own, touched


def _drain(table: Table, http: TestClient, runners: Table) -> None:
    pump(
        table.meta.client,
        boto3.client("dynamodbstreams", region_name="us-east-1"),
        table.name,
        handler=lambda event, _context: run_bots(runners, http, event["Records"]),
        max_iterations=6,
        sleep=lambda _: None,
    )


def test_the_stream_alone_drives_the_bots_through_a_game(
    alice: Client,
    http: TestClient,
    table: Table,
    runners_table: tuple[Table, set[tuple[str, str]]],
) -> None:
    runners, touched = runners_table
    game_id = table_of_bots(alice, marks_to_win=1)

    play_with_bots(alice, game_id, lambda: _drain(table, http, runners))

    # Exactly what the stack's IAM policy allows, and so nothing under GAME#.
    assert touched == {
        ("GetItem", "PLAYER"),
        ("Query", "PLAYER"),
        ("TransactWriteItems", "PLAYER"),
        ("TransactWriteItems", "TOKEN"),
    }


def test_a_persons_turn_and_a_vanished_player_are_left_alone(
    alice: Client, http: TestClient, table: Table, monkeypatch: pytest.MonkeyPatch
) -> None:
    def record(player_id: str) -> dict[str, Any]:
        def image(turn: bool) -> dict[str, Any]:
            return {"is_my_turn": {"BOOL": turn}, "version": {"N": "2"}}

        keys = {"PK": {"S": f"PLAYER#{player_id}"}, "SK": {"S": "GAME#g"}}
        body = {"Keys": keys, "OldImage": image(False), "NewImage": image(True)}
        return {"eventName": "MODIFY", "dynamodb": body}

    monkeypatch.setattr(handler, "play_turns", lambda *_: pytest.fail("not a bot"))
    run_bots(table, http, [record(alice.player_id), record("nobody")])


def test_lambda_handler_uses_the_configured_table_and_api(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[Any, ...]] = []
    monkeypatch.setattr(handler, "default_table", lambda: "table")
    monkeypatch.setattr(handler, "default_transport", lambda: "transport")
    monkeypatch.setattr(handler, "run_bots", lambda *args: calls.append(args))
    lambda_handler({"Records": ["r"]})
    lambda_handler({})
    assert calls == [("table", "transport", ["r"]), ("table", "transport", [])]
