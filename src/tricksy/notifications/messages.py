"""Pure ``dict -> (subject, body)`` renderers, one per notification kind (ROADMAP.md 4.1).

No I/O, no client library: the interesting part of a notification is its content, and content
should be assertable without a transport - the same property ``tricksy.cli.render`` has for the same
reason. These renderers do not decide who gets notified or when; that is ROADMAP.md 4.5's handler,
which will call the function it needs by name, the same way ``tricksy.cli``'s command handlers call
``render.render_game`` and friends directly rather than through a dispatch table.

Every dict shares ``game_id`` (game ids double as join codes, DESIGN.md §4.1) and
``recipient_username``.

``render_verify_contact`` (ROADMAP.md 4.2) and ``render_password_reset`` (ROADMAP.md 4.3) are the
odd ones out: neither is driven by a ``PLAYER#`` item transition the way the other two are
(4.5) - both are sent synchronously from the API layer, the moment a contact channel is added or
a reset is requested. Neither takes a ``recipient_username`` either: the address being verified,
or the token being redeemed, is enough to identify who is being written to.
"""

from __future__ import annotations

from typing import Any


def render_your_turn(data: dict[str, Any]) -> tuple[str, str]:
    """Expects: game_id, recipient_username."""
    game_id = data["game_id"]
    subject = f"It's your turn in game {game_id}"
    body = f"Hi {data['recipient_username']},\n\nGame {game_id} is waiting for you to move."
    return subject, body


def render_invite(data: dict[str, Any]) -> tuple[str, str]:
    """Expects: game_id, recipient_username, invited_by."""
    subject = "You've been invited to a table"
    body = (
        f"Hi {data['recipient_username']},\n\n"
        f"{data['invited_by']} has invited you to game {data['game_id']}."
    )
    return subject, body


def render_verify_contact(data: dict[str, Any]) -> tuple[str, str]:
    """Expects: address, token."""
    subject = "Verify this contact address"
    body = f"To verify {data['address']}, run:\n\n    tricksy contact confirm {data['token']}\n"
    return subject, body


def render_password_reset(data: dict[str, Any]) -> tuple[str, str]:
    """Expects: token."""
    subject = "Reset your password"
    body = f"To reset your password, run:\n\n    tricksy reset-password {data['token']}\n"
    return subject, body
