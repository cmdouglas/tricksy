"""Creating the table from the command line, as a local run does every time it starts."""

from __future__ import annotations

import pytest
from mypy_boto3_dynamodb.service_resource import Table

from tricksy.storage import schema


def test_running_it_again_leaves_the_table_and_what_is_in_it_alone(
    table: Table, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv(schema.ENDPOINT_URL_ENV, raising=False)
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.setenv(schema.TABLE_NAME_ENV, f"{table.name}-new")
    assert schema.main() == 0
    assert "created" in capsys.readouterr().out

    table.put_item(Item={"PK": "p", "SK": "s"})
    monkeypatch.setenv(schema.TABLE_NAME_ENV, table.name)
    assert schema.main() == 0
    assert "already exists" in capsys.readouterr().out
    assert "Item" in table.get_item(Key={"PK": "p", "SK": "s"})
