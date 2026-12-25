"""The bot accounts (ROADMAP.md 6.6, DESIGN.md §13.4).

A bot is an ordinary player whose profile says ``is_bot``. Nothing about seating, dealing or moving
treats it differently; the flag is there so people can see who they are playing with, and so that
"add a bot" can find one.

There are exactly as many as one table can need: whoever adds a bot is sitting in one of the four
seats, and a player may hold only one of them. The same three play at every table at once.

Create them once per table with::

    python -m tricksy.storage.bots
"""

from __future__ import annotations

import os
import secrets
import sys
from typing import TYPE_CHECKING, Final

import boto3

from .accounts import Player, create_player, get_player, player_for_username
from .errors import PlayerNotFound, UsernameTaken
from .schema import ENDPOINT_URL_ENV, TABLE_NAME_ENV

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.service_resource import Table

BOT_USERNAMES: Final = ("ace-bot", "deuce-bot", "trey-bot")


def list_bots(table: Table) -> tuple[Player, ...]:
    """The bot accounts that exist, in a fixed order. Skips a name that has not been created, and
    one that turns out to belong to a person who registered it first."""
    bots = []
    for username in BOT_USERNAMES:
        try:
            player = get_player(table, player_for_username(table, username))
        except PlayerNotFound:
            continue
        if player.is_bot:
            bots.append(player)
    return tuple(bots)


def create_bots(table: Table) -> tuple[Player, ...]:
    """Create whichever bot accounts are missing, and return all of them. Safe to run again.

    Nobody can sign in as a bot: each gets a random password that is thrown away here, and has no
    contact channel to reset it through.

    Raises :class:`~tricksy.storage.errors.UsernameTaken` if a person already has one of the names.
    """
    existing = {bot.username: bot for bot in list_bots(table)}
    return tuple(
        existing.get(username)
        or create_player(table, username, secrets.token_urlsafe(32), is_bot=True)
        for username in BOT_USERNAMES
    )


def main() -> int:
    """Creates the accounts in ``TRICKSY_TABLE_NAME``, with no default name for the same reason as
    :func:`tricksy.storage.schema.main`."""
    name = os.environ.get(TABLE_NAME_ENV)
    if not name:
        print(f"{TABLE_NAME_ENV} is not set", file=sys.stderr)
        return 1
    endpoint_url = os.environ.get(ENDPOINT_URL_ENV) or None
    table = boto3.resource("dynamodb", endpoint_url=endpoint_url).Table(name)
    try:
        bots = create_bots(table)
    except UsernameTaken as exc:
        print(f"cannot create the bots: {exc}", file=sys.stderr)
        return 1
    print(f"bots in {name!r}: {', '.join(bot.username for bot in bots)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
