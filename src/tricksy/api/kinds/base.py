"""What the API needs to speak of any game. The module for a game is its :class:`Kind`."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Protocol

from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ConfigDict, TypeAdapter, ValidationError

from tricksy.games.ids import PlayerId


class Strict(BaseModel):
    """Rejects unknown keys. A misspelled field is a client bug worth surfacing loudly, and it
    is the same reasoning that makes 42's ``HouseRules.options_for`` reject unrecognised option keys
    (DESIGN.md §5.1)."""

    model_config = ConfigDict(extra="forbid")


class Kind(Protocol):
    @property
    def REJECTIONS(self) -> Sequence[tuple[type[Exception], int, str]]:
        """Errors only this game's engine raises, each with its status and ``code``."""

    def parse_move(self, body: Any, actor: PlayerId) -> Any:
        """The move in the body of ``POST /games/{id}/moves``. Raises a 422 for the wrong shape."""

    def parse_house_rules(self, body: Any) -> Any:
        """The rules in a request's ``house_rules``, where anything left out has its default. Raises
        a 422 for the wrong shape and a 400 for rules that make no sense."""

    def house_rules_json(self, rules: Any) -> dict[str, Any]:
        """The rules as plain data for a client. Not shared with storage's codec, for the same
        reason projections keep their own encoders: that is a durable format, this a read-model."""

    def house_rules_choices(self) -> dict[str, Any]:
        """What a rule set may say, for a form that lets somebody write one."""


def validated[T](adapter: TypeAdapter[T], body: Any, *where: str) -> T:
    """``body`` as FastAPI would have read it, had the route been able to declare its type. Which
    one that is depends on the game, so it can be known only once the table has been read. ``where``
    is the field of the request that ``body`` came from."""
    try:
        return adapter.validate_python(body, from_attributes=True)
    except ValidationError as exc:
        raise RequestValidationError(
            [
                {**error, "loc": ("body", *where, *error["loc"])}
                for error in exc.errors(include_url=False)
            ],
            body=body,
        ) from exc
