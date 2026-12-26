"""Pure ``dict -> (subject, body)`` renderers, one per notification kind (ROADMAP.md 4.1).

No I/O, no client library: the interesting part of a notification is its content, and content
should be assertable without a transport - the same property ``tricksy.cli.render`` has for the same
reason. These renderers do not decide who gets notified or when; that is ROADMAP.md 4.5's handler,
which will call the function it needs by name, the same way ``tricksy.cli``'s command handlers call
``render.render_game`` and friends directly rather than through a dispatch table.

Every dict shares ``game_id`` (game ids double as join codes, DESIGN.md §4.1) and
``recipient_username``. Any of them may have ``web_url``, the site's address, and then links to it.

``render_verify_contact`` (ROADMAP.md 4.2) and ``render_password_reset`` (ROADMAP.md 4.3) are the
odd ones out: neither is driven by a ``PLAYER#`` item transition the way the other two are
(4.5) - both are sent synchronously from the API layer, the moment a contact channel is added or
a reset is requested. Neither takes a ``recipient_username`` either: the address being verified,
or the token being redeemed, is enough to identify who is being written to.
"""

from __future__ import annotations

from typing import Any


def _game_link(data: dict[str, Any]) -> str:
    web_url = data.get("web_url")
    return f"\n\n{web_url}/games/{data['game_id']}\n" if web_url else ""


def _token_instructions(data: dict[str, Any], purpose: str, page: str, command: str) -> str:
    """The token follows a ``#``, which browsers keep to themselves, so that it reaches no server's
    access log on the way to the page."""
    token, web_url = data["token"], data.get("web_url")
    run = f"run:\n\n    {command} {token}\n"
    if not web_url:
        return f"{purpose}, {run}"
    return f"{purpose}, open:\n\n{web_url}/{page}#{token}\n\nOr, from the command line, {run}"


def render_your_turn(data: dict[str, Any]) -> tuple[str, str]:
    """Expects: game_id, recipient_username."""
    game_id = data["game_id"]
    subject = f"It's your turn in game {game_id}"
    body = f"Hi {data['recipient_username']},\n\nGame {game_id} is waiting for you to move."
    body += _game_link(data)
    return subject, body


def render_invite(data: dict[str, Any]) -> tuple[str, str]:
    """Expects: game_id, recipient_username, invited_by."""
    subject = "You've been invited to a table"
    body = (
        f"Hi {data['recipient_username']},\n\n"
        f"{data['invited_by']} has invited you to game {data['game_id']}."
    )
    body += _game_link(data)
    return subject, body


def render_verify_contact(data: dict[str, Any]) -> tuple[str, str]:
    """Expects: address, token."""
    subject = "Verify this contact address"
    body = _token_instructions(
        data, f"To verify {data['address']}", "verify-email", "tricksy contact confirm"
    )
    return subject, body


def render_password_reset(data: dict[str, Any]) -> tuple[str, str]:
    """Expects: token."""
    subject = "Reset your password"
    body = _token_instructions(
        data, "To reset your password", "reset-password", "tricksy reset-password"
    )
    return subject, body
