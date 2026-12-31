"""Texas 42 over HTTP: the bodies its moves and house rules arrive in, and what is sent back.

As everywhere in the API, a model checks the shape and the engine decides everything else. In
particular no model here may name a contract (invariant 4).
"""

from __future__ import annotations

from typing import Annotated, Any, Final, Literal

from fastapi import status
from pydantic import BaseModel, Field, TypeAdapter

from tricksy.games.ids import PlayerId
from tricksy.games.texas42 import contracts
from tricksy.games.texas42.dominoes import parse as parse_domino
from tricksy.games.texas42.errors import UnknownContract
from tricksy.games.texas42.house_rules import (
    DEFAULT_CONTRACTS,
    DEFAULT_MARKS_TO_WIN,
    STANDARD_CONTRACT,
    HouseRules,
    OptionValue,
)
from tricksy.games.texas42.moves import (
    ConfirmBid,
    DeclareContract,
    Move,
    Pass,
    PlaceBid,
    PlayDomino,
)
from tricksy.games.texas42.suits import Suit

from ..errors import invalid_request
from .base import Strict, validated

REJECTIONS: Final = ((UnknownContract, status.HTTP_400_BAD_REQUEST, "UNKNOWN_CONTRACT"),)

_MOST_MARKS_TO_WIN: Final = 99


class BidBody(Strict):
    """A numeric bid (30-42) or a mark bid, which names a contract only for plunge.

    Which combinations are legal is the auction's business, not this model's."""

    kind: Literal["BID"] = "BID"
    contract: str | None = None
    points: int | None = Field(default=None, ge=30, le=42)
    marks: int | None = Field(default=None, ge=1)

    def to_move(self, actor: PlayerId) -> Move:
        return PlaceBid(actor=actor, contract=self.contract, points=self.points, marks=self.marks)


class PassBody(Strict):
    kind: Literal["PASS"] = "PASS"

    def to_move(self, actor: PlayerId) -> Move:
        return Pass(actor=actor)


class ConfirmBidBody(Strict):
    """The partner's public answer to a pending plunge (DESIGN.md §12). No endpoint of its own,
    because it is just another move."""

    kind: Literal["CONFIRM_BID"] = "CONFIRM_BID"
    accept: bool

    def to_move(self, actor: PlayerId) -> Move:
        return ConfirmBid(actor=actor, accept=self.accept)


class DeclareContractBody(Strict):
    """What the winner of the auction will play. ``contract`` may be left out when the bid settled
    it, and otherwise means standard."""

    kind: Literal["DECLARE_CONTRACT"] = "DECLARE_CONTRACT"
    contract: str | None = None
    trump: Suit | None = None

    def to_move(self, actor: PlayerId) -> Move:
        return DeclareContract(actor=actor, contract=self.contract, trump=self.trump)


class PlayDominoBody(Strict):
    """``domino`` is ``a-b`` notation (DESIGN.md §7); ``declared_suit`` names which end is the
    suit led, when the house rules allow it (DESIGN.md §5.2)."""

    kind: Literal["PLAY_DOMINO"] = "PLAY_DOMINO"
    domino: str = Field(max_length=8)
    declared_suit: Suit | None = None

    def to_move(self, actor: PlayerId) -> Move:
        try:
            domino = parse_domino(self.domino)
        except ValueError as exc:
            raise invalid_request(str(exc)) from exc
        return PlayDomino(actor=actor, domino=domino, declared_suit=self.declared_suit)


#: The ``kind`` tags are exactly the ones ``project`` puts on each entry of ``legal_moves``, so a
#: client can post a legal move straight back.
_MOVE: Final[
    TypeAdapter[BidBody | PassBody | ConfirmBidBody | DeclareContractBody | PlayDominoBody]
] = TypeAdapter(
    Annotated[
        BidBody | PassBody | ConfirmBidBody | DeclareContractBody | PlayDominoBody,
        Field(discriminator="kind"),
    ]
)


def parse_move(body: Any, actor: PlayerId) -> Move:
    return validated(_MOVE, body).to_move(actor)


class HouseRulesRequest(Strict):
    """The rule set for a new game (DESIGN.md §5.1).

    ``contract_options`` stays an untyped nested mapping on purpose: the core must never name a
    specific contract (invariant 4), and each contract declares its own option keys, which
    ``options_for`` validates against. Typing them here would move that knowledge into the API.
    """

    enabled_contracts: list[str] = Field(default_factory=lambda: sorted(DEFAULT_CONTRACTS))
    contract_options: dict[str, dict[str, int | bool | str]] = Field(default_factory=dict)
    doubles_are_own_suit: bool = False
    allow_declared_lead: Literal["never", "first_trick", "always"] = "never"
    marks_to_win: int = Field(default=DEFAULT_MARKS_TO_WIN, ge=1, le=_MOST_MARKS_TO_WIN)

    def to_domain(self) -> HouseRules:
        """``HouseRules.__post_init__`` raises ``ValueError`` on a structurally bad rule set;
        that is the client's fault, so it becomes a 400 here rather than escaping as a 500."""
        try:
            return HouseRules(
                enabled_contracts=frozenset(self.enabled_contracts),
                contract_options=self.contract_options,
                doubles_are_own_suit=self.doubles_are_own_suit,
                allow_declared_lead=self.allow_declared_lead,
                marks_to_win=self.marks_to_win,
            )
        except ValueError as exc:
            raise invalid_request(str(exc)) from exc


_HOUSE_RULES: Final = TypeAdapter(HouseRulesRequest)


def parse_house_rules(body: Any) -> HouseRules:
    return validated(_HOUSE_RULES, body, "house_rules").to_domain()


def house_rules_json(rules: HouseRules) -> dict[str, Any]:
    return {
        "enabled_contracts": sorted(rules.enabled_contracts),
        "contract_options": {
            name: dict(options) for name, options in sorted(rules.contract_options.items())
        },
        "doubles_are_own_suit": rules.doubles_are_own_suit,
        "allow_declared_lead": rules.allow_declared_lead,
        "marks_to_win": rules.marks_to_win,
    }


class OptionResponse(BaseModel):
    default: OptionValue
    minimum: int
    maximum: int


class ContractResponse(BaseModel):
    name: str
    #: Whether every table plays it.
    required: bool
    options: dict[str, OptionResponse]


class HouseRulesChoicesResponse(BaseModel):
    """What a house-rule set may say, for a form that lets somebody write one. Read from the
    contracts themselves, so that no client keeps a list of them."""

    contracts: list[ContractResponse]
    most_marks_to_win: int


def house_rules_choices() -> dict[str, Any]:
    return HouseRulesChoicesResponse(
        contracts=[_contract_response(name) for name in contracts.available()],
        most_marks_to_win=_MOST_MARKS_TO_WIN,
    ).model_dump()


def _contract_response(name: str) -> ContractResponse:
    contract = contracts.get(name)
    defaults = contract.option_defaults()
    return ContractResponse(
        name=name,
        required=name == STANDARD_CONTRACT,
        options={
            key: OptionResponse(default=defaults[key], minimum=least, maximum=most)
            for key, (least, most) in contract.option_limits().items()
        },
    )
