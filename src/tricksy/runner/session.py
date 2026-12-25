"""Signing a bot in, and reaching the API as it.

A bot's token is minted when it is needed and revoked straight after, so no secret is stored
anywhere for the deployed runner to look up (DESIGN.md §13.4). It is an ordinary token, and the API
treats it as one.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from typing import TYPE_CHECKING, Any, Final

import boto3
import urllib3

from tricksy.cli.api import ApiClient, Transport, TransportResponse
from tricksy.storage.accounts import hash_token, issue_token, list_tokens, revoke_token
from tricksy.storage.schema import ENDPOINT_URL_ENV, TABLE_NAME_ENV

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.service_resource import Table

API_URL_ENV: Final = "TRICKSY_API_URL"
_DEFAULT_API_URL: Final = "http://127.0.0.1:8000"

_LABEL: Final = "bot runner"
#: A run that is killed cannot revoke its token, and a player may only have so many. Anything this
#: old was left behind, since a run lasts a minute at most.
_ABANDONED_AFTER: Final = timedelta(hours=1)


@contextmanager
def signed_in(
    table: Table,
    player_id: str,
    transport: Transport,
    *,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> Iterator[ApiClient]:
    """An API client acting as this bot, signed out again at the end."""
    for device in list_tokens(table, player_id):
        if now() - datetime.fromisoformat(device.created_at) > _ABANDONED_AFTER:
            revoke_token(table, player_id, device.token_hash)
    token = issue_token(table, player_id, _LABEL, now=now)
    try:
        yield ApiClient(transport, token=token)
    finally:
        revoke_token(table, player_id, hash_token(token))


class _Response:
    def __init__(self, response: urllib3.BaseHTTPResponse) -> None:
        self.status_code = response.status
        self._response = response

    def json(self) -> Any:
        return self._response.json()


class UrllibTransport:
    """The CLI's ``Transport`` over urllib3, which boto3 already brings into the Lambda bundle. The
    CLI's own HTTP library is left out of it."""

    def __init__(self, base_url: str) -> None:
        self._base_url = base_url.rstrip("/")
        self._pool = urllib3.PoolManager(timeout=30.0)

    def request(
        self,
        method: str,
        url: str,
        *,
        json: Any = None,
        headers: Mapping[str, str] | None = None,
    ) -> TransportResponse:
        # No retries here: a failed run is retried whole, by the event source or the next poll.
        response = self._pool.request(
            method, self._base_url + url, json=json, headers=dict(headers or {}), retries=False
        )
        return _Response(response)


@lru_cache(maxsize=1)
def default_transport() -> Transport:
    return UrllibTransport(os.environ.get(API_URL_ENV) or _DEFAULT_API_URL)


@lru_cache(maxsize=1)
def default_table() -> Table:
    """No default name, for the reason :func:`tricksy.api.deps.get_table` gives."""
    name = os.environ.get(TABLE_NAME_ENV)
    if not name:
        raise RuntimeError(f"{TABLE_NAME_ENV} is not set")
    endpoint_url = os.environ.get(ENDPOINT_URL_ENV) or None
    return boto3.resource("dynamodb", endpoint_url=endpoint_url).Table(name)
