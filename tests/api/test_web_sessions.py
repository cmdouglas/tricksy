"""Signing in from a browser, with the token in a cookie (ROADMAP.md 8.2, DESIGN.md §6.1)."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from mangum import Mangum

from tricksy.api.app import app
from tricksy.api.deps import SESSION_COOKIE
from tricksy.notifications import WEB_URL_ENV

from ._helpers import PASSWORD, Client

_ALICE = {"username": "alice", "password": PASSWORD}


@pytest.fixture
def browser(client: TestClient) -> Iterator[TestClient]:
    """Keeps cookies, and like a real one will not send a ``Secure`` cookie over plain http."""
    with TestClient(app, base_url="https://testserver") as test_client:
        yield test_client


def test_registering_signs_the_browser_in_without_showing_it_the_token(browser: TestClient) -> None:
    response = browser.post("/web/players", json=_ALICE)

    assert response.status_code == 201
    assert set(response.json()) == {"player_id", "username"}
    assert browser.cookies[SESSION_COOKIE] not in response.text
    cookie = response.headers["set-cookie"]
    for attribute in ("HttpOnly", "SameSite=strict", "Secure", "Path=/", "Max-Age="):
        assert attribute in cookie
    assert browser.get("/players/me").json()["username"] == "alice"


def test_signing_in_and_out(browser: TestClient, alice: Client) -> None:
    assert browser.get("/players/me").status_code == 401
    assert browser.post("/web/sessions", json=_ALICE).status_code == 201
    token = browser.cookies[SESSION_COOKIE]
    assert browser.get("/players/me").json()["player_id"] == alice.player_id

    assert browser.delete("/sessions/current").status_code == 204

    assert SESSION_COOKIE not in browser.cookies
    stolen = {"Authorization": f"Bearer {token}"}
    assert browser.get("/players/me", headers=stolen).status_code == 401, "revoked, not forgotten"
    assert alice.get("/players/me").status_code == 200, "the other device is still signed in"


def test_a_wrong_password_sets_no_cookie(browser: TestClient, alice: Client) -> None:
    response = browser.post("/web/sessions", json=_ALICE | {"password": "not-the-password"})
    assert response.status_code == 401
    assert "set-cookie" not in response.headers


def test_a_header_is_used_before_a_cookie(browser: TestClient, bob: Client) -> None:
    browser.post("/web/players", json=_ALICE)
    assert browser.get("/players/me", headers=bob.auth).json()["username"] == "bob"
    assert browser.get("/players/me", headers={"Authorization": "nonsense"}).status_code == 401


@pytest.mark.parametrize(
    ("site", "secure"),
    [("http://127.0.0.1:8080", False), ("https://play.example.com", True)],
)
def test_the_cookie_is_secure_unless_the_site_is_plain_http(
    browser: TestClient, monkeypatch: pytest.MonkeyPatch, site: str, secure: bool
) -> None:
    monkeypatch.setenv(WEB_URL_ENV, site)
    response = browser.post("/web/players", json=_ALICE)
    assert ("Secure" in response.headers["set-cookie"]) is secure


def test_another_site_cannot_sign_a_browser_in(browser: TestClient, alice: Client) -> None:
    """A form on any page can post here, but only as one of the types a form can send."""
    response = browser.post(
        "/web/sessions", content=json.dumps(_ALICE), headers={"Content-Type": "text/plain"}
    )
    assert response.status_code == 422


@pytest.fixture
def event_loop_for_mangum() -> Iterator[None]:
    """Mangum runs the app on the thread's current loop, and warns if it has to make one."""
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    yield
    asyncio.set_event_loop(None)
    loop.close()


@pytest.mark.usefixtures("client", "event_loop_for_mangum")
def test_the_cookie_survives_api_gateway() -> None:
    """HTTP APIs carry cookies outside the headers, in both directions."""

    def call(method: str, path: str, body: Any = None, cookies: list[str] | None = None) -> Any:
        event = {
            "version": "2.0",
            "routeKey": "$default",
            "rawPath": path,
            "rawQueryString": "",
            "headers": {"content-type": "application/json", "host": "api.example.com"},
            "cookies": cookies or [],
            "requestContext": {
                "http": {
                    "method": method,
                    "path": path,
                    "protocol": "HTTP/1.1",
                    "sourceIp": "127.0.0.1",
                }
            },
            "body": json.dumps(body) if body is not None else None,
            "isBase64Encoded": False,
        }
        context: Any = None
        return Mangum(app, lifespan="off")(event, context)

    registered = call("POST", "/web/players", _ALICE)
    assert registered["statusCode"] == 201
    (cookie,) = registered["cookies"]
    me = call("GET", "/players/me", cookies=[cookie.partition(";")[0]])
    assert json.loads(me["body"])["username"] == "alice"
