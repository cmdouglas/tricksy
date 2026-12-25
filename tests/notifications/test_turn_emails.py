"""A turn is emailed only if it is still waiting when its time comes (ROADMAP.md 8.1)."""

from __future__ import annotations

from typing import Any

import boto3
import pytest
from moto import mock_aws
from mypy_boto3_dynamodb.service_resource import Table

from tricksy.notifications import turn_emails
from tricksy.notifications.turn_emails import deliver, send_if_waiting
from tricksy.notifications.turn_queue import (
    QUEUE_URL_ENV,
    LocalTurnQueue,
    Turn,
    default_queue,
)
from tricksy.storage.bots import create_bots

from ._helpers import FakeSender, player_with_contact


def _seat(table: Table, player_id: str, *, version: int, is_my_turn: bool = True) -> None:
    table.put_item(
        Item={
            "PK": f"PLAYER#{player_id}",
            "SK": "GAME#g1",
            "is_my_turn": is_my_turn,
            "version": version,
        }
    )


def test_a_turn_nobody_has_taken_is_mailed_once(table: Table) -> None:
    alice = player_with_contact(table, "alice")
    _seat(table, alice, version=4)
    sender = FakeSender()

    send_if_waiting(table, sender, Turn("g1", alice, 4))
    send_if_waiting(table, sender, Turn("g1", alice, 4))  # redelivered

    (email,) = sender.sent
    assert email.to == "alice@example.com"
    assert "your turn" in email.subject and "g1" in email.subject


@pytest.mark.parametrize(
    ("version", "is_my_turn"),
    [(5, False), (6, True)],
    ids=["moved", "moved, and their turn has come round again"],
)
def test_a_turn_already_taken_is_not_mailed(table: Table, version: int, is_my_turn: bool) -> None:
    alice = player_with_contact(table, "alice")
    _seat(table, alice, version=version, is_my_turn=is_my_turn)
    sender = FakeSender()

    send_if_waiting(table, sender, Turn("g1", alice, 4))

    assert sender.sent == []


def test_each_turn_left_waiting_is_mailed(table: Table) -> None:
    alice = player_with_contact(table, "alice")
    sender = FakeSender()
    for version in (4, 9):
        _seat(table, alice, version=version)
        send_if_waiting(table, sender, Turn("g1", alice, version))

    assert len(sender.sent) == 2


def test_a_turn_that_could_not_be_mailed_is_tried_again(table: Table) -> None:
    alice = player_with_contact(table, "alice")
    _seat(table, alice, version=4)
    sender = FakeSender(fail_next=RuntimeError("SES is down"))

    with pytest.raises(RuntimeError):
        send_if_waiting(table, sender, Turn("g1", alice, 4))
    send_if_waiting(table, sender, Turn("g1", alice, 4))

    assert len(sender.sent) == 1


@pytest.mark.parametrize("contact", [{"verified": False}, {"notify": False}, {"kind": "sms"}])
def test_nothing_goes_to_an_address_that_cannot_or_should_not_have_it(
    table: Table, contact: dict[str, Any]
) -> None:
    alice = player_with_contact(table, "alice", **contact)
    _seat(table, alice, version=4)
    sender = FakeSender()

    send_if_waiting(table, sender, Turn("g1", alice, 4))

    assert sender.sent == []


def test_a_bot_and_a_missing_player_are_never_mailed(table: Table) -> None:
    """Nothing here knows what a bot is. They have no address, and that is enough."""
    sender = FakeSender()
    for player_id in (create_bots(table)[0].player_id, "nobody"):
        _seat(table, player_id, version=4)
        send_if_waiting(table, sender, Turn("g1", player_id, 4))
    send_if_waiting(table, sender, Turn("no such game", "nobody", 4))

    assert sender.sent == []


def test_the_local_queue_holds_each_turn_for_its_delay() -> None:
    now = [0.0]
    queue = LocalTurnQueue(delay=600, clock=lambda: now[0])
    first, second = Turn("g1", "alice", 4), Turn("g2", "bob", 7)
    queue.put(first)
    now[0] = 300
    queue.put(second)

    now[0] = 599
    assert queue.due() is None
    now[0] = 600
    assert queue.due() == {"Records": [{"body": first.to_json()}]}
    assert queue.due() is None
    now[0] = 900
    assert queue.due() == {"Records": [{"body": second.to_json()}]}


@mock_aws
def test_the_sqs_queue_carries_a_turn_to_the_lambda(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    sqs: Any = boto3.client("sqs", region_name="us-east-1")
    url = sqs.create_queue(QueueName="turns")["QueueUrl"]
    monkeypatch.setenv(QUEUE_URL_ENV, url)
    default_queue().put(Turn("g1", "alice", 4))
    (message,) = sqs.receive_message(QueueUrl=url)["Messages"]

    handled: list[Turn] = []
    monkeypatch.setattr(turn_emails, "default_table", lambda: None)
    monkeypatch.setattr(turn_emails, "send_if_waiting", lambda _t, _s, turn: handled.append(turn))
    turn_emails.lambda_handler({"Records": [{"body": message["Body"]}]})
    assert handled == [Turn("g1", "alice", 4)]


def test_a_missing_queue_is_an_error_rather_than_a_silence(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(QUEUE_URL_ENV, raising=False)
    with pytest.raises(RuntimeError, match=QUEUE_URL_ENV):
        default_queue()


def test_what_the_local_queue_hands_over_is_what_deliver_takes(table: Table) -> None:
    alice = player_with_contact(table, "alice")
    _seat(table, alice, version=4)
    queue, sender = LocalTurnQueue(delay=0), FakeSender()
    queue.put(Turn("g1", alice, 4))
    event = queue.due()
    assert event is not None

    deliver(table, sender, event)

    assert len(sender.sent) == 1
