"""The bot accounts (ROADMAP.md 6.6)."""

from __future__ import annotations

import pytest
from mypy_boto3_dynamodb.service_resource import Table

from tricksy.storage import bots
from tricksy.storage.accounts import create_player, get_player
from tricksy.storage.bots import BOT_USERNAMES, create_bots, list_bots
from tricksy.storage.errors import UsernameTaken
from tricksy.storage.schema import ENDPOINT_URL_ENV, TABLE_NAME_ENV


def test_there_are_none_until_they_are_created(table: Table) -> None:
    assert list_bots(table) == ()


def test_creating_them_again_changes_nothing(table: Table) -> None:
    created = create_bots(table)

    assert [bot.username for bot in created] == list(BOT_USERNAMES)
    assert all(bot.is_bot and bot.contacts == () for bot in created)
    assert create_bots(table) == list_bots(table) == created


def test_a_person_with_a_bots_name_is_never_mistaken_for_one(table: Table) -> None:
    create_player(table, BOT_USERNAMES[1], "correct-horse-battery")

    with pytest.raises(UsernameTaken):
        create_bots(table)

    assert [bot.username for bot in list_bots(table)] == [BOT_USERNAMES[0]]


def test_a_profile_from_before_bots_existed_is_a_person(table: Table) -> None:
    player = create_player(table, "alice", "correct-horse-battery")
    table.update_item(
        Key={"PK": f"PLAYER#{player.player_id}", "SK": "PROFILE"},
        UpdateExpression="REMOVE is_bot",
    )
    assert get_player(table, player.player_id).is_bot is False


def test_the_entry_point_refuses_to_guess_a_table(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(TABLE_NAME_ENV, raising=False)
    assert bots.main() == 1


def test_the_entry_point_creates_them(table: Table, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(TABLE_NAME_ENV, table.name)
    monkeypatch.delenv(ENDPOINT_URL_ENV, raising=False)
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    assert bots.main() == 0
    assert len(list_bots(table)) == len(BOT_USERNAMES)
