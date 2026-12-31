"""Spades over HTTP: the bodies its moves and house rules arrive in, and what is sent back.

As everywhere in the API, a model checks the shape and the engine decides everything else.
"""

from __future__ import annotations

from typing import Annotated, Any, Final, Literal

from pydantic import BaseModel, Field, TypeAdapter

from tricksy.games.ids import PlayerId
from tricksy.games.spades.cards import DECK_NAMES, DeckName
from tricksy.games.spades.cards import parse as parse_card
from tricksy.games.spades.house_rules import LIMITS, HouseRules
from tricksy.games.spades.moves import LookAtHand, Move, PlaceBid, PlayCard

from ..errors import invalid_request
from .base import Strict, validated

#: It raises only what every engine does.
REJECTIONS: Final[tuple[tuple[type[Exception], int, str], ...]] = ()

_USUAL: Final = HouseRules()


class BidBody(Strict):
    """How many tricks, where 0 is nil, and whether it is a blind one. When either may be bid is the
    engine's business."""

    kind: Literal["BID"] = "BID"
    tricks: int = Field(ge=0, le=13)
    blind: bool = False

    def to_move(self, actor: PlayerId) -> Move:
        return PlaceBid(actor=actor, tricks=self.tricks, blind=self.blind)


class LookBody(Strict):
    """To see one's hand, and so give up bidding blind nil on it."""

    kind: Literal["LOOK"] = "LOOK"

    def to_move(self, actor: PlayerId) -> Move:
        return LookAtHand(actor=actor)


class PlayCardBody(Strict):
    """``card`` is a rank and a suit, such as ``QS`` or ``TH``, or a joker, ``BJ`` or ``LJ``."""

    kind: Literal["PLAY_CARD"] = "PLAY_CARD"
    card: str = Field(max_length=8)

    def to_move(self, actor: PlayerId) -> Move:
        try:
            card = parse_card(self.card)
        except ValueError as exc:
            raise invalid_request(str(exc)) from exc
        return PlayCard(actor=actor, card=card)


#: The ``kind`` tags are exactly the ones ``project`` puts on each entry of ``legal_moves``, so a
#: client can post a legal move straight back.
_MOVE: Final[TypeAdapter[BidBody | LookBody | PlayCardBody]] = TypeAdapter(
    Annotated[BidBody | LookBody | PlayCardBody, Field(discriminator="kind")]
)


def parse_move(body: Any, actor: PlayerId) -> Move:
    return validated(_MOVE, body).to_move(actor)


class HouseRulesRequest(Strict):
    """Anything left out has the engine's own default, and the engine checks the limits."""

    points_to_win: int = _USUAL.points_to_win
    nil: bool = _USUAL.nil
    bags_per_penalty: int = _USUAL.bags_per_penalty
    bag_penalty: int = _USUAL.bag_penalty
    losing_score: int | None = _USUAL.losing_score
    deck: DeckName = _USUAL.deck
    lowest_club_leads: bool = _USUAL.lowest_club_leads
    blind_nil_behind: int | None = _USUAL.blind_nil_behind

    def to_domain(self) -> HouseRules:
        try:
            return HouseRules(**self.model_dump())
        except ValueError as exc:
            raise invalid_request(str(exc)) from exc


_HOUSE_RULES: Final = TypeAdapter(HouseRulesRequest)


def parse_house_rules(body: Any) -> HouseRules:
    return validated(_HOUSE_RULES, body, "house_rules").to_domain()


def house_rules_json(rules: HouseRules) -> dict[str, Any]:
    return {
        "points_to_win": rules.points_to_win,
        "nil": rules.nil,
        "bags_per_penalty": rules.bags_per_penalty,
        "bag_penalty": rules.bag_penalty,
        "losing_score": rules.losing_score,
        "deck": rules.deck,
        "lowest_club_leads": rules.lowest_club_leads,
        "blind_nil_behind": rules.blind_nil_behind,
    }


class NumberResponse(BaseModel):
    #: ``None`` where the rule can be left out, and usually is.
    default: int | None
    minimum: int
    maximum: int


class HouseRulesChoicesResponse(BaseModel):
    """What a rule set may say. Read from the engine, so that no client keeps a list."""

    numbers: dict[str, NumberResponse]
    decks: list[str]


def house_rules_choices() -> dict[str, Any]:
    return HouseRulesChoicesResponse(
        numbers={
            name: NumberResponse(default=getattr(_USUAL, name), minimum=least, maximum=most)
            for name, (least, most) in LIMITS.items()
        },
        decks=list(DECK_NAMES),
    ).model_dump()
