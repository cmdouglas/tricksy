"""Telling somebody it is their turn, once they have had time to notice (DESIGN.md §8).

The Lambda entry point for the delayed queue in :mod:`~tricksy.notifications.turn_queue`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from tricksy.storage.accounts import get_player

from .handler import default_table, recipient_email
from .messages import render_your_turn
from .sender import EmailSender, get_sender
from .turn_queue import Turn
from .web import web_url

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.service_resource import Table

_NOTIFIED_VERSION_ATTR = "notified_version"


def send_if_waiting(table: Table, sender: EmailSender, turn: Turn) -> None:
    """Email ``turn``'s player, unless the game has moved on or they have been told already.

    The version is what makes this right. If it is their turn again but at a later version, they
    have been playing, and that later turn has its own place in the queue.
    """
    key = {"PK": f"PLAYER#{turn.player_id}", "SK": f"GAME#{turn.game_id}"}
    item = table.get_item(Key=key, ConsistentRead=True).get("Item")
    if item is None or not item.get("is_my_turn") or item.get("version") != turn.version:
        return
    if item.get(_NOTIFIED_VERSION_ATTR) == turn.version:
        return
    try:
        player = get_player(table, turn.player_id)
    except KeyError:
        return
    to = recipient_email(player)
    if to is None:
        return
    subject, body = render_your_turn(
        {"game_id": turn.game_id, "recipient_username": player.username, "web_url": web_url()}
    )
    sender.send(to, subject, body)
    # After the send, so that one that failed is tried again when the queue redelivers it.
    table.update_item(
        Key=key,
        UpdateExpression=f"SET {_NOTIFIED_VERSION_ATTR} = :version",
        ExpressionAttributeValues={":version": turn.version},
    )


def deliver(table: Table, sender: EmailSender, event: dict[str, Any]) -> None:
    for record in event["Records"]:
        send_if_waiting(table, sender, Turn.from_json(record["body"]))


def lambda_handler(event: dict[str, Any], context: Any = None) -> None:
    deliver(default_table(), get_sender(), event)
