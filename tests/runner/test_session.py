"""Signing a bot in and out, and the transport it uses in Lambda."""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from fastapi.testclient import TestClient
from mypy_boto3_dynamodb.service_resource import Table

from tricksy.cli.api import ApiClient, ApiError
from tricksy.runner.session import UrllibTransport, signed_in
from tricksy.storage.accounts import issue_token, list_tokens
from tricksy.storage.bots import list_bots


def test_the_token_works_and_does_not_outlive_the_run(http: TestClient, table: Table) -> None:
    bot = list_bots(table)[0]
    with signed_in(table, bot.player_id, http) as client:
        assert client.request("GET", "/players/me")["is_bot"] is True
        assert len(list_tokens(table, bot.player_id)) == 1
    assert list_tokens(table, bot.player_id) == ()

    with pytest.raises(ApiError, match="not valid"):
        client.request("GET", "/players/me")


def test_a_run_that_fails_still_signs_out(http: TestClient, table: Table) -> None:
    bot = list_bots(table)[0]
    with pytest.raises(RuntimeError), signed_in(table, bot.player_id, http):
        raise RuntimeError
    assert list_tokens(table, bot.player_id) == ()


def test_tokens_left_by_a_killed_run_are_cleared_but_a_live_one_is_not(
    http: TestClient, table: Table
) -> None:
    bot = list_bots(table)[0]
    now = datetime.now(UTC)
    issue_token(table, bot.player_id, "killed", now=lambda: now - timedelta(hours=2))
    issue_token(table, bot.player_id, "running", now=lambda: now - timedelta(minutes=1))
    with signed_in(table, bot.player_id, http):
        pass
    assert [device.label for device in list_tokens(table, bot.player_id)] == ["running"]


class _Echo(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        reply = {"path": self.path, "body": body, "auth": self.headers["Authorization"]}
        self._send(200, reply)

    def do_GET(self) -> None:
        self._send(409, {"error": {"code": "OUT_OF_TURN", "message": "wait"}})

    def _send(self, status: int, reply: object) -> None:
        self.send_response(status)
        self.end_headers()
        self.wfile.write(json.dumps(reply).encode())

    def log_message(self, format: str, *args: object) -> None:
        pass


@pytest.fixture
def echo_url() -> Iterator[str]:
    server = HTTPServer(("127.0.0.1", 0), _Echo)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}/"
    server.shutdown()
    thread.join()
    server.server_close()


def test_the_lambda_transport_speaks_the_clients_protocol(echo_url: str) -> None:
    client = ApiClient(UrllibTransport(echo_url), token="t")
    assert client.request("POST", "/x", json={"a": 1}) == {
        "path": "/x",
        "body": {"a": 1},
        "auth": "Bearer t",
    }
    with pytest.raises(ApiError) as caught:
        client.request("GET", "/x")
    assert caught.value.code == "OUT_OF_TURN"
