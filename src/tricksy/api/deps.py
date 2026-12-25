"""Request-scoped dependencies: the table handle and the authenticated caller (ROADMAP.md 2.4).

Both are FastAPI dependencies rather than module-level lookups, for the same reason the storage
layer takes a ``Table`` argument instead of owning a connection: it makes them overridable. The
contract tests swap :func:`get_table` for a moto-backed table through
``app.dependency_overrides``, and nothing in the handlers has to know.

The boto3 resource itself is built once per process and cached. On Lambda that means one
connection pool per warm container rather than one per request, which is the whole reason the
handler module is imported at cold start rather than inside the function.
"""

from __future__ import annotations

import os
from functools import lru_cache
from typing import TYPE_CHECKING, Annotated, Any

import boto3
from fastapi import Cookie, Depends, Header, Response

from tricksy.games.texas42.state import PlayerId
from tricksy.notifications import EmailSender, get_sender, web_url
from tricksy.storage.accounts import player_for_token

from .errors import not_authenticated

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.service_resource import Table
else:
    # FastAPI evaluates ``TableDep`` at runtime, where the stubs are not installed (they are a dev
    # dependency, so not in the Lambda bundle). It never looks at the type of a ``Depends``.
    Table = Any

#: Overridable so a local run can point at DynamoDB Local without editing code.
TABLE_NAME_ENV = "TRICKSY_TABLE_NAME"
ENDPOINT_URL_ENV = "TRICKSY_DYNAMODB_ENDPOINT"


@lru_cache(maxsize=1)
def _resource() -> object:
    endpoint_url = os.environ.get(ENDPOINT_URL_ENV) or None
    return boto3.resource("dynamodb", endpoint_url=endpoint_url)


def get_table() -> Table:
    """The DynamoDB table every handler writes through.

    Overridden wholesale in tests. In production it reads ``TRICKSY_TABLE_NAME``; there is no
    default, because silently defaulting to a table name is how a test run ends up writing to
    production.
    """
    name = os.environ.get(TABLE_NAME_ENV)
    if not name:
        raise RuntimeError(f"{TABLE_NAME_ENV} is not set")
    table: Table = _resource().Table(name)  # type: ignore[attr-defined]
    return table


TableDep = Annotated[Table, Depends(get_table)]
#: Overridden wholesale in tests, the same way ``get_table`` is - see
#: ``tricksy.notifications.sender`` for the environment variable that picks the production
#: implementation.
EmailSenderDep = Annotated[EmailSender, Depends(get_sender)]


#: Holds a browser's bearer token (DESIGN.md §6.1).
SESSION_COOKIE = "tricksy_session"

#: Tokens do not expire, and this is the longest a browser will keep a cookie.
_COOKIE_MAX_AGE = 400 * 24 * 60 * 60


def _cookie_attributes() -> dict[str, Any]:
    """``Secure`` unless the site itself is on plain ``http``, as it is on a developer's machine."""
    secure = not (web_url() or "").startswith("http://")
    return {"path": "/", "httponly": True, "samesite": "strict", "secure": secure}


def set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(SESSION_COOKIE, token, max_age=_COOKIE_MAX_AGE, **_cookie_attributes())


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE, **_cookie_attributes())


def get_bearer_token(
    authorization: Annotated[str | None, Header()] = None,
    session: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
) -> str:
    """The raw token from ``Authorization: Bearer <token>`` or, without that header, from the cookie
    a browser signed in with.

    Separate from :func:`get_current_player` because signing out needs the token itself, to
    revoke exactly the one this request arrived with rather than every device a player has.
    """
    if not authorization:
        if session:
            return session
        raise not_authenticated()
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise not_authenticated("expected an 'Authorization: Bearer <token>' header")
    return token.strip()


BearerToken = Annotated[str, Depends(get_bearer_token)]


def get_current_player(table: TableDep, token: BearerToken) -> PlayerId:
    """Resolves the bearer token to a player id (DESIGN.md §6.1).

    A missing or malformed header is a 401 raised by :func:`get_bearer_token`; a well-formed
    token that does not resolve is a 401 raised by ``player_for_token``. Neither response says
    whether the token was ever valid.
    """
    return player_for_token(table, token)


CurrentPlayer = Annotated[PlayerId, Depends(get_current_player)]


def get_idempotency_key(
    idempotency_key: Annotated[str | None, Header()] = None,
) -> str | None:
    """The client-generated request id from the ``Idempotency-Key`` header (DESIGN.md §6).

    Optional: without it a resubmitted move is simply applied twice if it is still legal, which is
    the client's problem to avoid. With it, ``repository.append`` makes the retry a no-op that
    returns the original result.
    """
    return idempotency_key


IdempotencyKey = Annotated[str | None, Depends(get_idempotency_key)]
