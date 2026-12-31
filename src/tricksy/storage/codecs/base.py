"""What storage needs to write any game down. The module for a game is its codec."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Protocol

#: A plain, JSON-shaped attribute map - the boundary a codec exists to draw. ``Any`` is deliberate
#: here: everywhere else trades it for real types, but this is the wire format itself.
type AttributeMap = dict[str, Any]


class Codec(Protocol):
    def encode_game_state(self, state: Any, /) -> AttributeMap: ...

    def decode_game_state(self, data: Mapping[str, Any], /) -> Any: ...

    def encode_house_rules(self, rules: Any, /) -> AttributeMap: ...

    def decode_house_rules(self, data: Mapping[str, Any], /) -> Any: ...

    def encode_event(self, event: Any, /) -> AttributeMap: ...

    def decode_event(self, data: Mapping[str, Any], /) -> Any: ...
