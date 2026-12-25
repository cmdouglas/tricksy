"""The bot runner's Lambda entry point: a turn passing to a bot wakes it up.

It watches the same stream as the notifier and asks the same question of it, so it uses the
notifier's own answer to "whose turn has just started". Its own function, though, so that a slow or
failing bot cannot hold up anybody's email.

Streams delivers at least once and in batches. A record for a turn already taken costs one read:
:func:`~tricksy.runner.turns.play_turns` finds nothing to do.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import TYPE_CHECKING, Any

from tricksy.cli.api import Transport
from tricksy.notifications.handler import notifications_for
from tricksy.storage.accounts import get_player

from .session import default_table, default_transport, signed_in
from .turns import play_turns

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.service_resource import Table


def run_bots(table: Table, transport: Transport, records: Iterable[Mapping[str, Any]]) -> None:
    """Take every turn that ``records`` say has just started for a bot."""
    turns = dict.fromkeys(
        (notification.player_id, notification.game_id)
        for notification in notifications_for(records)
        if notification.kind == "your_turn"
    )
    for player_id, game_id in turns:
        if _is_bot(table, player_id):
            with signed_in(table, player_id, transport) as client:
                play_turns(client, game_id, player_id)


def _is_bot(table: Table, player_id: str) -> bool:
    try:
        return get_player(table, player_id).is_bot
    except KeyError:
        return False


def lambda_handler(event: dict[str, Any], context: Any = None) -> None:
    run_bots(default_table(), default_transport(), event.get("Records", []))
