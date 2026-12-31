from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from mypy_boto3_dynamodb.service_resource import Table

from tricksy.api.app import app
from tricksy.api.deps import get_table
from tricksy.bots.texas42 import policy
from tricksy.storage.bots import create_bots

from ..api._helpers import Client


@pytest.fixture
def quick_bots(monkeypatch: pytest.MonkeyPatch) -> None:
    """How well they play is ``tests/bots``'s business."""
    monkeypatch.setattr(policy, "_BIDDING_FACTOR", 1)


@pytest.fixture
def http(table: Table, quick_bots: None) -> Iterator[TestClient]:
    create_bots(table)
    app.dependency_overrides[get_table] = lambda: table
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


@pytest.fixture
def alice(http: TestClient) -> Client:
    return Client.register(http, "alice")
