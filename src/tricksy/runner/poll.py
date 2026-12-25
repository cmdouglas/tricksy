"""Playing the bots without a stream: ask each one which games are waiting for it, and play them.

This is how bots play against a local API. It is also the way to rescue a deployed game whose bot
failed for good, since it looks at every game rather than waiting to be told of a turn::

    python -m tricksy.runner.poll           # keep playing
    python -m tricksy.runner.poll --once    # take whatever turns are waiting, then stop

It reads ``TRICKSY_API_URL`` as the CLI does, and ``TRICKSY_TABLE_NAME`` and
``TRICKSY_DYNAMODB_ENDPOINT`` as the API does.
"""

from __future__ import annotations

import argparse
import sys
import time
from contextlib import ExitStack
from typing import TYPE_CHECKING, Final

from tricksy.cli.api import ApiClient, Transport
from tricksy.storage.bots import list_bots

from .session import default_table, default_transport, signed_in
from .turns import play_turns

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.service_resource import Table

_INTERVAL_SECONDS: Final = 1.0


def play_waiting(clients: dict[str, ApiClient]) -> int:
    """Take every turn now waiting for one of ``clients``, keyed by player id. Returns the number of
    moves made."""
    return sum(
        play_turns(client, game["game_id"], player_id)
        for player_id, client in clients.items()
        for game in client.request("GET", "/players/me/games")["games"]
        if game["is_my_turn"]
    )


def poll(table: Table, transport: Transport, *, once: bool = False) -> None:
    """Play for every bot until interrupted, or until no bot has a turn waiting if ``once``."""
    with ExitStack() as sessions:
        clients = {
            bot.player_id: sessions.enter_context(signed_in(table, bot.player_id, transport))
            for bot in list_bots(table)
        }
        while True:
            # One bot's move is often what gives the next its turn, so do not pause between them.
            if play_waiting(clients):
                continue
            if once:
                return
            time.sleep(_INTERVAL_SECONDS)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Take the bots' turns.")
    parser.add_argument("--once", action="store_true", help="stop when no bot has a turn waiting")
    args = parser.parse_args(argv)
    table = default_table()
    if not list_bots(table):
        print("there are no bots - run: python -m tricksy.storage.bots", file=sys.stderr)
        return 1
    try:
        poll(table, default_transport(), once=args.once)
    except KeyboardInterrupt:
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
