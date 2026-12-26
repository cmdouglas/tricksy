"""The stream's Lambda entry point: who has something to be told (DESIGN.md §8).

Watches ``PLAYER#<playerId>`` items for two things worth an email: it becoming somebody's turn, and
an invitation. :func:`notifications_for` is the pure half, records in and a list of what happened
out. :func:`send_notifications` acts on it: an invitation is mailed at once, and a turn is queued
for :mod:`~tricksy.notifications.turn_emails`, which mails it only if it is still waiting later.

``tests/notifications/test_layering.py`` keeps this package from importing anything that could reach
``STATE``, so it never sees a hand.
"""

from __future__ import annotations

import os
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from functools import lru_cache
from typing import TYPE_CHECKING, Any, Literal

import boto3
from botocore.exceptions import ClientError

from tricksy.storage.accounts import Player, get_player

from .messages import render_invite
from .records import transition_from_record
from .sender import EmailSender, get_sender
from .turn_queue import Turn, TurnQueue, default_queue
from .web import web_url

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.service_resource import Table

#: Same env vars tricksy.api.deps and tricksy.notifications.pump read, so a shell already set up for
#: one needs nothing extra to run this too.
TABLE_NAME_ENV = "TRICKSY_TABLE_NAME"
ENDPOINT_URL_ENV = "TRICKSY_DYNAMODB_ENDPOINT"

NotificationKind = Literal["your_turn", "invite"]

#: Set on an ``INVITE#`` item once it has been dealt with.
_NOTIFIED_ATTR = "notified"


@dataclass(frozen=True, slots=True)
class Notification:
    """Something that happened to one player, without going back to the stream record."""

    kind: NotificationKind
    game_id: str
    player_id: str
    version: int | None = None  # of the game, for your_turn
    invited_by: str | None = None  # for invite


def _as_version(value: Any) -> int | None:
    """Stream numbers decode to ``Decimal``. ``None`` if the item has no version, which is so until
    the game is dealt."""
    return int(value) if isinstance(value, (int, Decimal)) else None


def notifications_for(records: Iterable[Mapping[str, Any]]) -> list[Notification]:
    """What ``records`` say happened. Pure.

    A move stamps the game's new version on all four players' items, so "it is your turn, at a
    version it was not at before" is every position somebody has to act in. That includes winning a
    trick and having to lead the next, when it was already their turn.
    """
    notifications: list[Notification] = []
    for record in records:
        transition = transition_from_record(record)
        pk = transition.keys.get("PK")
        if not isinstance(pk, str) or not pk.startswith("PLAYER#"):
            continue
        player_id = pk.removeprefix("PLAYER#")
        sk = transition.keys.get("SK")
        if not isinstance(sk, str):
            continue

        if sk.startswith("GAME#"):
            old, new = transition.old, transition.new
            if old is None or new is None:
                # Taking a seat, or a removal. Neither is a turn.
                continue
            game_id = sk.removeprefix("GAME#")
            version, before = _as_version(new.get("version")), _as_version(old.get("version"))
            if version is None or not new.get("is_my_turn"):
                continue
            # Writes that are not moves, such as this package's own, leave the version alone.
            if before is None or version > before:
                notifications.append(Notification("your_turn", game_id, player_id, version=version))
        elif sk.startswith("INVITE#"):
            if transition.event_name != "INSERT" or transition.new is None:
                continue
            game_id = sk.removeprefix("INVITE#")
            invited_by = transition.new.get("invited_by")
            notifications.append(
                Notification(
                    "invite",
                    game_id,
                    player_id,
                    invited_by=invited_by if isinstance(invited_by, str) else None,
                )
            )
    return notifications


def recipient_email(player: Player) -> str | None:
    for contact in player.contacts:
        if contact.kind == "email" and contact.verified and contact.notify:
            return contact.address
    return None


def send_notifications(
    table: Table, sender: EmailSender, turns: TurnQueue, records: Iterable[Mapping[str, Any]]
) -> None:
    """The I/O half. Safe to repeat with the same records: an invitation is marked once dealt with,
    and :func:`~tricksy.notifications.turn_emails.send_if_waiting` marks a turn."""
    for notification in notifications_for(records):
        if notification.kind == "invite":
            _send_invite(table, sender, notification)
        else:
            assert notification.version is not None
            turns.put(Turn(notification.game_id, notification.player_id, notification.version))


def _send_invite(table: Table, sender: EmailSender, invite: Notification) -> None:
    key = {"PK": f"PLAYER#{invite.player_id}", "SK": f"INVITE#{invite.game_id}"}
    item = table.get_item(Key=key, ConsistentRead=True).get("Item")
    if item is None or item.get(_NOTIFIED_ATTR):  # withdrawn, or dealt with
        return
    try:
        player = get_player(table, invite.player_id)
    except KeyError:
        player = None
    to = recipient_email(player) if player is not None else None
    if player is not None and to is not None:
        subject, body = render_invite(
            {
                "game_id": invite.game_id,
                "recipient_username": player.username,
                "invited_by": invite.invited_by,
                "web_url": web_url(),
            }
        )
        sender.send(to, subject, body)
    # Only now, so that a send that failed is tried again when the batch is. The cost is a second
    # email if the process dies between the two, which beats losing the only one.
    try:
        table.update_item(
            Key=key,
            UpdateExpression=f"SET {_NOTIFIED_ATTR} = :true",
            # An update would otherwise bring back an invitation withdrawn in the meantime.
            ConditionExpression="attribute_exists(PK)",
            ExpressionAttributeValues={":true": True},
        )
    except ClientError as exc:
        if exc.response["Error"]["Code"] != "ConditionalCheckFailedException":
            raise


@lru_cache(maxsize=1)
def _resource() -> object:
    endpoint_url = os.environ.get(ENDPOINT_URL_ENV) or None
    return boto3.resource("dynamodb", endpoint_url=endpoint_url)


def default_table() -> Table:
    name = os.environ.get(TABLE_NAME_ENV)
    if not name:
        raise RuntimeError(f"{TABLE_NAME_ENV} is not set")
    table: Table = _resource().Table(name)  # type: ignore[attr-defined]
    return table


def lambda_handler(event: dict[str, Any], context: Any = None) -> None:
    send_notifications(default_table(), get_sender(), default_queue(), event.get("Records", []))
