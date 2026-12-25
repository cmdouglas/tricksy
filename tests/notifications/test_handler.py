"""ROADMAP.md 4.5: the notification handler - who gets told what, and when."""

from __future__ import annotations

from typing import Any

import pytest
from boto3.dynamodb.types import TypeSerializer
from mypy_boto3_dynamodb.service_resource import Table

from tricksy.notifications import handler
from tricksy.notifications.handler import Notification, notifications_for, send_notifications
from tricksy.notifications.turn_queue import Turn
from tricksy.storage.invites import invite_player, revoke_invite

from ._helpers import FakeSender, player_with_contact

_serializer = TypeSerializer()


def _image(**attrs: Any) -> dict[str, Any]:
    return {key: _serializer.serialize(value) for key, value in attrs.items()}


def _record(
    event_name: str,
    *,
    pk: str,
    sk: str,
    old: dict[str, Any] | None = None,
    new: dict[str, Any] | None = None,
) -> dict[str, Any]:
    body: dict[str, Any] = {"Keys": _image(PK=pk, SK=sk)}
    if old is not None:
        body["OldImage"] = _image(PK=pk, SK=sk, **old)
    if new is not None:
        body["NewImage"] = _image(PK=pk, SK=sk, **new)
    return {"eventName": event_name, "dynamodb": body}


def _game_record(
    player_id: str,
    game_id: str,
    *,
    old: dict[str, Any],
    new: dict[str, Any],
    event_name: str = "MODIFY",
) -> dict[str, Any]:
    return _record(event_name, pk=f"PLAYER#{player_id}", sk=f"GAME#{game_id}", old=old, new=new)


def _invite_record(
    player_id: str, game_id: str, *, event_name: str = "INSERT", **new: Any
) -> dict[str, Any]:
    return _record(event_name, pk=f"PLAYER#{player_id}", sk=f"INVITE#{game_id}", new=new)


# ------------------------------------------------------------------------- notifications_for


def test_your_turn_transition_is_classified() -> None:
    record = _game_record(
        "p1",
        "g1",
        old={"is_my_turn": False, "status": "ACTIVE", "version": 3},
        new={"is_my_turn": True, "status": "ACTIVE", "version": 4},
    )

    assert notifications_for([record]) == [Notification("your_turn", "g1", "p1", version=4)]


def test_leading_again_after_winning_a_trick_is_a_new_turn() -> None:
    record = _game_record(
        "p1",
        "g1",
        old={"is_my_turn": True, "status": "ACTIVE", "version": 8},
        new={"is_my_turn": True, "status": "ACTIVE", "version": 9},
    )

    assert notifications_for([record]) == [Notification("your_turn", "g1", "p1", version=9)]


def test_the_first_turn_of_a_game_counts() -> None:
    """A seat has no version until the game is dealt."""
    record = _game_record(
        "p1",
        "g1",
        old={"is_my_turn": False, "status": "WAITING"},
        new={"is_my_turn": True, "status": "ACTIVE", "version": 1},
    )

    assert notifications_for([record]) == [Notification("your_turn", "g1", "p1", version=1)]


def test_the_end_of_a_game_says_nothing() -> None:
    record = _game_record(
        "p1",
        "g1",
        old={"is_my_turn": True, "status": "ACTIVE", "version": 9},
        new={"is_my_turn": False, "status": "COMPLETE", "version": 10},
    )

    assert notifications_for([record]) == []


def test_invite_insert_is_classified() -> None:
    record = _invite_record("p1", "g1", invited_by="north", created_at="2026-01-01T00:00:00")

    assert notifications_for([record]) == [Notification("invite", "g1", "p1", invited_by="north")]


def test_initial_join_insert_is_not_a_your_turn_transition() -> None:
    """lobby.join_seat's first write to a PLAYER#/GAME# item has no old image at all - even if
    the joiner happens to be the dealer and is_my_turn is already true, there was no flip."""
    record = _record(
        "INSERT",
        pk="PLAYER#p1",
        sk="GAME#g1",
        new={"is_my_turn": True, "status": "WAITING", "version": 1},
    )

    assert notifications_for([record]) == []


def test_own_dedup_write_is_ignored() -> None:
    """The handler's own claim only touches notified_version - is_my_turn/status are unchanged -
    so the MODIFY record it produces must match neither rule, or the handler would notify itself
    forever."""
    record = _game_record(
        "p1",
        "g1",
        old={"is_my_turn": True, "status": "ACTIVE", "version": 4, "notified_version": 3},
        new={"is_my_turn": True, "status": "ACTIVE", "version": 4, "notified_version": 4},
    )

    assert notifications_for([record]) == []


def test_remove_of_game_item_is_ignored() -> None:
    record = _record(
        "REMOVE",
        pk="PLAYER#p1",
        sk="GAME#g1",
        old={"is_my_turn": True, "status": "ACTIVE", "version": 4},
    )

    assert notifications_for([record]) == []


def test_remove_of_invite_is_ignored() -> None:
    """A revoked or declined invite must not fire - only an INSERT does."""
    record = _record("REMOVE", pk="PLAYER#p1", sk="INVITE#g1", old={"invited_by": "north"})

    assert notifications_for([record]) == []


def test_modify_of_invite_is_ignored() -> None:
    """A re-invite overwrites rather than raising (invites.py), producing a MODIFY - only the
    first INSERT should ever notify."""
    record = _record(
        "MODIFY",
        pk="PLAYER#p1",
        sk="INVITE#g1",
        old={"invited_by": "north"},
        new={"invited_by": "north"},
    )

    assert notifications_for([record]) == []


def test_non_player_partition_records_are_ignored() -> None:
    records = [
        _record("MODIFY", pk="GAME#g1", sk="EVENT#000001", new={"type": "PLAY_DOMINO"}),
        _record("MODIFY", pk="GAME#g1", sk="STATE", old={"version": 1}, new={"version": 2}),
        _record("MODIFY", pk="GAME#g1", sk="META", new={"status": "ACTIVE"}),
    ]

    assert notifications_for(records) == []


def test_other_player_sk_prefixes_are_ignored() -> None:
    records = [
        _record("MODIFY", pk="PLAYER#p1", sk="PROFILE", new={"username": "p1"}),
        _record("INSERT", pk="PLAYER#p1", sk="TOKEN#abc", new={"label": "phone"}),
        _record("INSERT", pk="PLAYER#p1", sk="RULESET#abc", new={"name": "my rules"}),
    ]

    assert notifications_for(records) == []


# ------------------------------------------------------------------------- send_notifications


class _Recorder:
    def __init__(self) -> None:
        self.turns: list[Turn] = []

    def put(self, turn: Turn) -> None:
        self.turns.append(turn)


def _invited(table: Table, username: str = "alice", **contact: Any) -> tuple[str, dict[str, Any]]:
    """Somebody with an invitation to g1, and the stream record that says so."""
    player_id = player_with_contact(table, username, **contact)
    invite_player(table, "g1", player_id, username, inviter_username="north")
    return player_id, _invite_record(player_id, "g1", invited_by="north")


def _is_marked(table: Table, player_id: str) -> bool:
    item = table.get_item(Key={"PK": f"PLAYER#{player_id}", "SK": "INVITE#g1"})["Item"]
    return bool(item.get("notified"))


def test_a_turn_is_queued_and_not_mailed(table: Table) -> None:
    player_id = player_with_contact(table, "alice")
    record = _game_record(
        player_id,
        "g1",
        old={"is_my_turn": False, "version": 3},
        new={"is_my_turn": True, "version": 4},
    )
    sender, turns = FakeSender(), _Recorder()

    send_notifications(table, sender, turns, [record])

    assert turns.turns == [Turn("g1", player_id, 4)]
    assert sender.sent == []


def test_an_invitation_is_mailed_at_once_and_only_once(table: Table) -> None:
    player_id, record = _invited(table)
    sender = FakeSender()

    send_notifications(table, sender, _Recorder(), [record])
    send_notifications(table, sender, _Recorder(), [record])  # redelivered

    assert [email.to for email in sender.sent] == ["alice@example.com"]
    assert "north" in sender.sent[0].body
    assert _is_marked(table, player_id)


def test_an_invitation_that_could_not_be_sent_is_tried_again(table: Table) -> None:
    player_id, record = _invited(table)
    sender = FakeSender(fail_next=RuntimeError("SES is down"))

    with pytest.raises(RuntimeError):
        send_notifications(table, sender, _Recorder(), [record])
    assert not _is_marked(table, player_id)

    send_notifications(table, sender, _Recorder(), [record])
    assert len(sender.sent) == 1


def test_a_withdrawn_invitation_is_not_mailed_or_brought_back(table: Table) -> None:
    player_id, record = _invited(table)
    revoke_invite(table, "g1", player_id)
    sender = FakeSender()

    send_notifications(table, sender, _Recorder(), [record])

    assert sender.sent == []
    assert "Item" not in table.get_item(Key={"PK": f"PLAYER#{player_id}", "SK": "INVITE#g1"})


@pytest.mark.parametrize("contact", [{"verified": False}, {"notify": False}, {"kind": "sms"}])
def test_an_invitation_with_nowhere_to_go_is_done_with(
    table: Table, contact: dict[str, Any]
) -> None:
    player_id, record = _invited(table, **contact)
    sender = FakeSender()

    send_notifications(table, sender, _Recorder(), [record])

    assert sender.sent == []
    assert _is_marked(table, player_id)


# ------------------------------------------------------------------------- lambda_handler


def test_lambda_handler_passes_the_records_on(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[Any, ...]] = []
    monkeypatch.setattr(handler, "default_table", lambda: "table")
    monkeypatch.setattr(handler, "get_sender", lambda: "sender")
    monkeypatch.setattr(handler, "default_queue", lambda: "queue")
    monkeypatch.setattr(handler, "send_notifications", lambda *args: calls.append(args))

    handler.lambda_handler({"Records": ["r"]})
    handler.lambda_handler({})

    assert calls == [("table", "sender", "queue", ["r"]), ("table", "sender", "queue", [])]
