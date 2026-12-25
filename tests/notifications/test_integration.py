"""The Phase 4 milestone (ROADMAP.md 4.7): a real game, played over HTTP against a real API,
notified by the real pump against real DynamoDB Local - not a spy standing in for any of them.

Every other test in this package proves one layer at a time: ``test_handler.py`` proves the
classifier and the dedup/recipient-filtering logic against moto, ``test_pump.py`` proves the pump
decodes a real stream correctly, ``tests/api/test_contacts.py`` proves the verification round
trip over HTTP. This test proves the seam between all of them still holds when nothing is faked
except the outbound mail transport - the same "moto is an approximation, DynamoDB Local is not"
reasoning ``tests/storage/test_repository_integration.py`` and ``tests/api/test_api_integration.py``
already give for their own layers.

Marked ``integration`` and excluded from the default run, since it needs Docker: run it with
``uv run pytest -m integration``.
"""

from __future__ import annotations

import re
from collections.abc import Iterator

import boto3
import pytest
from fastapi.testclient import TestClient
from mypy_boto3_dynamodb.client import DynamoDBClient
from mypy_boto3_dynamodb.service_resource import Table
from mypy_boto3_dynamodbstreams.client import DynamoDBStreamsClient

from tricksy.api.app import app
from tricksy.api.deps import get_table
from tricksy.notifications import get_sender
from tricksy.notifications.handler import send_notifications
from tricksy.notifications.pump import poll
from tricksy.notifications.turn_emails import deliver
from tricksy.notifications.turn_queue import DELAY_SECONDS, LocalTurnQueue

from ..api._helpers import Client, seated_game, submit, whose_turn
from ._helpers import FakeSender

pytestmark = pytest.mark.integration

#: One of the four never verifies its contact, so the test proves the unverified gate end to end
#: against real infra rather than only through test_handler.py's moto-backed unit tests.
_UNVERIFIED_USERNAME = "dave"
_USERNAMES = ("alice", "bob", "carol", _UNVERIFIED_USERNAME)


@pytest.fixture
def fake_sender() -> FakeSender:
    return FakeSender()


@pytest.fixture
def real_client(real_table: Table, fake_sender: FakeSender) -> Iterator[TestClient]:
    """The same app ``tests/api/test_api_integration.py``'s ``real_client`` drives, with mail
    routed to a recording sender the same way ``tests/api/conftest.py``'s moto-backed ``client``
    already does - only the table is real here, not the transport."""
    app.dependency_overrides[get_table] = lambda: real_table
    app.dependency_overrides[get_sender] = lambda: fake_sender
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def players(real_client: TestClient) -> list[Client]:
    return [Client.register(real_client, name) for name in _USERNAMES]


@pytest.fixture
def dynamodb_client(dynamodb_local: str) -> DynamoDBClient:
    return boto3.client(
        "dynamodb",
        endpoint_url=dynamodb_local,
        region_name="us-east-1",
        aws_access_key_id="local",
        aws_secret_access_key="local",
    )


@pytest.fixture
def streams_client(dynamodb_local: str) -> DynamoDBStreamsClient:
    return boto3.client(
        "dynamodbstreams",
        endpoint_url=dynamodb_local,
        region_name="us-east-1",
        aws_access_key_id="local",
        aws_secret_access_key="local",
    )


def _token_from(sender: FakeSender) -> str:
    match = re.search(r"tricksy contact confirm (\S+)", sender.sent[-1].body)
    assert match is not None, sender.sent[-1].body
    return match.group(1)


def _verify_email(real_client: TestClient, player: Client, fake_sender: FakeSender) -> str:
    """The real HTTP round trip ``tests/api/test_contacts.py`` already proves, driven here for
    real: add a contact, mail a verification token, redeem it signed out."""
    address = f"{player.username}@example.com"
    response = player.post("/players/me/contacts", {"kind": "email", "address": address})
    assert response.status_code == 201, response.text
    response = player.post(f"/players/me/contacts/{address}/verification")
    assert response.status_code == 202, response.text
    token = _token_from(fake_sender)
    response = real_client.post("/contacts/verify", json={"token": token})
    assert response.status_code == 204, response.text
    return address


@pytest.fixture
def addresses(
    players: list[Client], real_client: TestClient, fake_sender: FakeSender
) -> dict[str, str | None]:
    """username -> verified email address, or ``None`` for the one player who adds a contact but
    never verifies it."""
    result: dict[str, str | None] = {}
    for player in players:
        if player.username == _UNVERIFIED_USERNAME:
            response = player.post(
                "/players/me/contacts",
                {"kind": "email", "address": f"{player.username}@example.com"},
            )
            assert response.status_code == 201, response.text
            result[player.username] = None
        else:
            result[player.username] = _verify_email(real_client, player, fake_sender)
    fake_sender.sent.clear()  # only gameplay notifications matter below
    return result


def test_only_a_turn_left_waiting_is_mailed(
    players: list[Client],
    addresses: dict[str, str | None],
    real_table: Table,
    fake_sender: FakeSender,
    dynamodb_client: DynamoDBClient,
    streams_client: DynamoDBStreamsClient,
) -> None:
    now = [0.0]
    turns = LocalTurnQueue(clock=lambda: now[0])

    def pump() -> list[str]:
        """Read the stream, mail whatever is due, and return who that went to. Each call reads the
        stream from its start, so every turn so far is delivered again every time."""
        before = len(fake_sender.sent)

        def send_due_turns() -> None:
            if (event := turns.due()) is not None:
                deliver(real_table, fake_sender, event)

        poll(
            dynamodb_client,
            streams_client,
            real_table.name,
            lambda event, _ctx: send_notifications(
                real_table, fake_sender, turns, event["Records"]
            ),
            after_cycle=send_due_turns,
            max_iterations=1,
            sleep=lambda _: None,
        )
        return [email.to for email in fake_sender.sent[before:]]

    game_id = seated_game(players, marks_to_win=1)
    mailed_while_leading_again = False
    previous = None
    for number in range(200):
        player, view = whose_turn(players, game_id)
        assert pump() == [], "nobody has had ten minutes yet"
        if number % 2:  # every other turn is left waiting
            now[0] += DELAY_SECONDS
            address = addresses[player.username]
            assert pump() == ([address] if address is not None else [])
            assert pump() == [], "one email for one turn"
            mailed_while_leading_again |= address is not None and player is previous
        previous = player
        response = submit(player, game_id, view["legal_moves"][0])
        assert response.status_code == 200, response.text
        if response.json()["status"] == "COMPLETE":
            break

    assert mailed_while_leading_again, "no winner of a trick was ever left waiting to lead the next"
    now[0] += DELAY_SECONDS
    assert pump() == [], "a finished game is nobody's turn"
