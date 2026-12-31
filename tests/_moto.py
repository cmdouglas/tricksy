from __future__ import annotations

from moto.core.models import DEFAULT_ACCOUNT_ID
from moto.dynamodb.models import dynamodb_backends
from mypy_boto3_dynamodb.service_resource import Table


def without_stream(table: Table) -> Table:
    """For tests that play whole games and never read the stream. For every transaction moto copies
    the whole table, and with it all the stream has ever held: both images of a game's state for
    each move so far. ``UpdateTable`` does not make it stop."""
    backend = dynamodb_backends[DEFAULT_ACCOUNT_ID][table.meta.client.meta.region_name]
    assert backend.tables[table.name].stream_shard is not None
    backend.tables[table.name].stream_shard = None
    return table
