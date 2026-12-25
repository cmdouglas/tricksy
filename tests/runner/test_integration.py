"""The Phase 6 milestone (ROADMAP.md 6.7): one person and three bots play a whole game through the
public API, the bots woken by a real DynamoDB Local stream and nothing else."""

from __future__ import annotations

from collections.abc import Iterator

import boto3
import pytest
from fastapi.testclient import TestClient
from mypy_boto3_dynamodb.service_resource import Table

from tricksy.api.app import app
from tricksy.api.deps import get_table
from tricksy.notifications.pump import poll as pump
from tricksy.runner.handler import run_bots
from tricksy.storage.bots import create_bots

from ..api._helpers import Client
from ._helpers import play_with_bots, table_of_bots

pytestmark = pytest.mark.integration


@pytest.fixture
def real_http(real_table: Table) -> Iterator[TestClient]:
    create_bots(real_table)
    app.dependency_overrides[get_table] = lambda: real_table
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


def test_a_person_and_three_bots_play_to_the_end(
    real_http: TestClient, real_table: Table, dynamodb_local: str
) -> None:
    alice = Client.register(real_http, "alice")
    streams = boto3.client(
        "dynamodbstreams",
        endpoint_url=dynamodb_local,
        region_name="us-east-1",
        aws_access_key_id="local",
        aws_secret_access_key="local",
    )

    def drain() -> None:
        """Every drain re-reads the stream from its start, so all the turns already taken are
        delivered again each time. A bot moving twice would soon wreck the game."""
        pump(
            real_table.meta.client,
            streams,
            real_table.name,
            handler=lambda event, _context: run_bots(real_table, real_http, event["Records"]),
            max_iterations=6,
            sleep=lambda _: None,
        )

    game_id = table_of_bots(alice, marks_to_win=1)
    play_with_bots(alice, game_id, drain)
