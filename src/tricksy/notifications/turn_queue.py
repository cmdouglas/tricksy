"""Turns waiting to be worth an email (DESIGN.md §8).

A turn is put here when it starts and comes out :data:`DELAY_SECONDS` later, when
:mod:`~tricksy.notifications.turn_emails` decides whether to say anything. On AWS the waiting is
done by an SQS queue with a delivery delay, set in ``infra/stack.py``. Locally it is done by
:class:`LocalTurnQueue`, inside ``pump``.
"""

from __future__ import annotations

import json
import os
import time
from collections import deque
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from typing import Any, Final, Protocol

import boto3

#: How long a turn waits before it is worth an email. SQS allows at most 900.
DELAY_SECONDS: Final = 600

QUEUE_URL_ENV = "TRICKSY_TURN_EMAIL_QUEUE_URL"


@dataclass(frozen=True, slots=True)
class Turn:
    """Somebody has to act in a game that has reached ``version``."""

    game_id: str
    player_id: str
    version: int

    def to_json(self) -> str:
        return json.dumps(asdict(self))

    @classmethod
    def from_json(cls, text: str) -> Turn:
        return cls(**json.loads(text))


class TurnQueue(Protocol):
    def put(self, turn: Turn) -> None: ...


class SqsTurnQueue:
    def __init__(self, url: str) -> None:
        self._url = url
        # Untyped, like the sender's SES client, to avoid another stubs package.
        self._client: Any = boto3.client("sqs")

    def put(self, turn: Turn) -> None:
        self._client.send_message(QueueUrl=self._url, MessageBody=turn.to_json())


@dataclass(slots=True)
class LocalTurnQueue:
    """The same in memory. Nothing is lost by restarting: the pump reads the stream again from its
    start, which puts every turn back, and those already over or already mailed come to nothing."""

    delay: float = DELAY_SECONDS
    clock: Callable[[], float] = time.monotonic
    _waiting: deque[tuple[float, Turn]] = field(default_factory=deque)

    def put(self, turn: Turn) -> None:
        self._waiting.append((self.clock() + self.delay, turn))

    def due(self) -> dict[str, Any] | None:
        """The turns whose time has come, as the event SQS would deliver, or ``None``."""
        turns = []
        while self._waiting and self._waiting[0][0] <= self.clock():
            turns.append(self._waiting.popleft()[1])
        return {"Records": [{"body": turn.to_json()} for turn in turns]} if turns else None


def default_queue() -> TurnQueue:
    url = os.environ.get(QUEUE_URL_ENV)
    if not url:
        raise RuntimeError(f"{QUEUE_URL_ENV} is not set")
    return SqsTurnQueue(url)
