"""Request and response bodies (ROADMAP.md 2.3).

Two conventions here are worth knowing before reading the models.

**Requests validate shape, not rules.** Pydantic's job stops at "is this JSON the right shape and
are the primitives in range". Whether a bid is legal, whether a rule set is coherent, whether a
tile is in your hand - all of that belongs to the engine, which already does it and is the only
place it should be done (invariant 4 in particular: no model here may enumerate contract names).

**Whatever depends on the game is in** :mod:`.kinds`: the bodies of moves and house rules, which a
request can be checked against only once it is known which game it is about.

**Responses do not re-declare the projected view.** Each engine's ``project``
is the one gate hidden information passes through (invariant 5). A pydantic mirror of its output
would be a second definition of that shape, sitting next to the gate and free to drift away from
it - and a drifted mirror is exactly how a field leaks. So ``GameResponse.view`` is typed as an
opaque mapping and passed through untouched. The cost is that the OpenAPI schema describes the
view as a free-form object; the benefit is that there is exactly one description of what a player
may see, and it is executable.
"""

from __future__ import annotations

from enum import IntEnum, StrEnum
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, Field
from pydantic_core import PydanticKnownError

from tricksy.games.ids import PlayerId
from tricksy.games.registry import DEFAULT_KIND, ENGINES
from tricksy.storage.accounts import MAX_CONTACTS, ContactChannel, Player
from tricksy.storage.lobby import GamesPage, GameSummary, Lobby
from tricksy.storage.rule_sets import PREBUILT, RuleSet

from .kinds import KINDS
from .kinds.base import Strict

_Username = Annotated[str, Field(min_length=1, max_length=32, pattern=r"^[A-Za-z0-9_.-]+$")]
_Password = Annotated[str, Field(min_length=8, max_length=256)]


def _is_a_game(kind: str) -> str:
    """Refused as a ``Literal`` of the games would refuse it, which has to be written out."""
    if kind not in ENGINES:
        raise PydanticKnownError("literal_error", {"expected": " or ".join(map(repr, ENGINES))})
    return kind


#: Which game. Left out it is 42, so a client from before there was another keeps working.
GameKind = Annotated[
    str, AfterValidator(_is_a_game), Field(json_schema_extra={"enum": list(ENGINES)})
]


class ContactChannelModel(Strict):
    """A way to reach a player. ``kind`` is an open string rather than an enum so Phase 4 can add
    a channel without a schema change here (DESIGN.md §12)."""

    kind: str = Field(max_length=32)
    address: str = Field(max_length=256)

    def to_domain(self) -> ContactChannel:
        return ContactChannel(kind=self.kind, address=self.address)


class RegisterRequest(Strict):
    username: _Username
    password: _Password
    contacts: list[ContactChannelModel] = Field(default_factory=list, max_length=MAX_CONTACTS)
    device_label: str = Field(default="", max_length=64)


class SignInRequest(Strict):
    username: _Username
    password: str = Field(max_length=256)
    device_label: str = Field(default="", max_length=64)


class SignedInResponse(BaseModel):
    """A browser signed in. Its token is in the cookie and nowhere a page's scripts can read."""

    player_id: PlayerId
    username: str


class TokenResponse(BaseModel):
    """The one time a token's plaintext is in a response body (DESIGN.md §6.1)."""

    player_id: PlayerId
    username: str
    token: str


class DeviceResponse(BaseModel):
    token_hash: str
    label: str
    created_at: str
    last_used_at: str


class ContactResponse(BaseModel):
    kind: str
    address: str
    verified: bool
    notify: bool

    @classmethod
    def of(cls, contact: ContactChannel) -> ContactResponse:
        return cls(
            kind=contact.kind,
            address=contact.address,
            verified=contact.verified,
            notify=contact.notify,
        )


class ContactListResponse(BaseModel):
    contacts: list[ContactResponse]


class SetContactNotifyRequest(Strict):
    """The ``PATCH /players/me/contacts/{address}`` body - the mute toggle (DESIGN.md §6.1)."""

    notify: bool


class VerifyContactRequest(Strict):
    """The ``POST /contacts/verify`` body. The token is the whole credential (DESIGN.md §6.1),
    so this endpoint takes no other identifying information."""

    token: str


class PasswordResetRequest(Strict):
    """The ``POST /password-resets`` body (DESIGN.md §6.1). Answered ``202`` unconditionally,
    whether or not the username exists - the same reason sign-in never says which half of a
    credential was wrong."""

    username: _Username


class PasswordResetConfirmRequest(Strict):
    """The ``POST /password-resets/confirm`` body. The token is the whole credential, the same
    way ``VerifyContactRequest``'s is, so this carries no other identifying information besides
    the new password itself."""

    token: str
    new_password: _Password


class PlayerResponse(BaseModel):
    player_id: PlayerId
    username: str
    contacts: list[ContactResponse]
    created_at: str
    is_bot: bool
    devices: list[DeviceResponse]

    @classmethod
    def of(cls, player: Player, devices: list[DeviceResponse]) -> PlayerResponse:
        return cls(
            player_id=player.player_id,
            username=player.username,
            contacts=[ContactResponse.of(c) for c in player.contacts],
            created_at=player.created_at,
            is_bot=player.is_bot,
            devices=devices,
        )


class RuleSetRequest(Strict):
    """What to replace a named house-rule set with (DESIGN.md §5.1)."""

    name: str = Field(min_length=1, max_length=64)
    #: In the shape of the game it is for, so it is checked by that game's ``parse_house_rules``.
    house_rules: Any = Field(default_factory=dict)


class NewRuleSetRequest(RuleSetRequest):
    """A house-rule set to save. Which game it is for never changes, so only this can say."""

    kind: GameKind = DEFAULT_KIND


class RuleSetResponse(BaseModel):
    rule_set_id: str
    name: str
    kind: str
    house_rules: dict[str, Any]
    #: Whether it comes with the server, so that nobody can change or delete it.
    prebuilt: bool
    created_at: str | None

    @classmethod
    def of(cls, rule_set: RuleSet) -> RuleSetResponse:
        return cls(
            rule_set_id=rule_set.rule_set_id,
            name=rule_set.name,
            kind=rule_set.kind,
            house_rules=KINDS[rule_set.kind].house_rules_json(rule_set.rules),
            prebuilt=rule_set in PREBUILT,
            created_at=rule_set.created_at,
        )


class RuleSetListResponse(BaseModel):
    rule_sets: list[RuleSetResponse]


class Seat(IntEnum):
    """Every game so far seats four."""

    NORTH = 0
    EAST = 1
    SOUTH = 2
    WEST = 3


class CreateGameRequest(Strict):
    """Takes either an inline house-rule body or a saved ``rule_set_id``, never both -
    :func:`tricksy.api.app._resolve_house_rules` is what tells "not supplied" apart from "supplied
    as the default", since ``house_rules`` has a ``default_factory``."""

    kind: GameKind = DEFAULT_KIND
    seat: Seat = Seat.NORTH
    #: In the shape of the game it is for, so it is checked by that game's ``parse_house_rules``.
    house_rules: Any = Field(default_factory=dict)
    rule_set_id: str | None = None
    visibility: Literal["public", "invite_only"] = "public"
    #: Without one, an invite-only table's review is private and any other's is public.
    review_visibility: Literal["public", "private"] | None = None
    #: Usernames of people to invite as soon as there is a table.
    invites: list[_Username] = Field(default_factory=list, max_length=10)
    #: Makes no difference for a game that no bot plays: its tables never take any.
    allow_bots: bool = True


class JoinGameRequest(Strict):
    seat: Seat


class AddBotRequest(Strict):
    """Which seat to put a bot in (DESIGN.md §13.4). Which bot is the server's choice."""

    seat: Seat


class FoundPlayerResponse(BaseModel):
    player_id: PlayerId
    username: str


class PlayerSearchResponse(BaseModel):
    players: list[FoundPlayerResponse]


class InviteRequest(Strict):
    """Invite a player to a table by username (DESIGN.md §6.2)."""

    username: _Username


class InviteResponse(BaseModel):
    game_id: str
    player_id: PlayerId
    username: str


class InvitedPlayerResponse(BaseModel):
    player_id: PlayerId
    username: str
    created_at: str


class GameInvitesResponse(BaseModel):
    """Who is currently invited to a table (DESIGN.md §6.2) - the host-side counterpart to
    ``InviteListResponse``."""

    invites: list[InvitedPlayerResponse]


class SeatResponse(BaseModel):
    seat: int
    player_id: PlayerId
    username: str
    is_bot: bool


class ReviewResponse(BaseModel):
    """A finished game, hand by hand. As with ``GameResponse.view``, the shape of a hand belongs to
    the engine's ``review`` and is not repeated here. Says who played and by
    what rules too, since somebody who was not in the game cannot read those anywhere else."""

    game_id: str
    kind: str
    seats: list[SeatResponse]
    seat_count: int
    house_rules: dict[str, Any]
    hands: list[dict[str, Any]]

    @classmethod
    def of(cls, lobby: Lobby, hands: list[dict[str, Any]]) -> ReviewResponse:
        return cls(
            game_id=lobby.game_id,
            kind=lobby.kind,
            seats=_seats(lobby),
            seat_count=lobby.seat_count,
            house_rules=KINDS[lobby.kind].house_rules_json(lobby.config),
            hands=hands,
        )


def _seats(lobby: Lobby) -> list[SeatResponse]:
    return [
        SeatResponse(seat=seat, player_id=a.player_id, username=a.username, is_bot=a.is_bot)
        for seat, a in sorted(lobby.seats.items())
    ]


class GameResponse(BaseModel):
    """A game as one player sees it.

    ``view`` is ``None`` for a caller who is not seated - there is either no state yet to project
    (the game is still filling its lobby) or, per DESIGN.md §6.2, a non-seated caller simply never
    reaches the engine's ``project``, which stays the one gate hidden
    information passes through even as who may *read* a lobby widens. See this module's docstring
    for why ``view`` is not modelled field by field.

    ``version`` is the stored state version ``view`` was projected from, and is ``None`` exactly
    when ``view`` is. It is read-only: no request accepts one (DESIGN.md §6). A client may build an
    ``Idempotency-Key`` from it, so that two attempts at the same turn count as one move.
    """

    game_id: str
    kind: str
    status: str
    visibility: str
    review_visibility: str
    seats: list[SeatResponse]
    seat_count: int
    allow_bots: bool
    house_rules: dict[str, Any]
    version: int | None = None
    view: dict[str, Any] | None = None

    @classmethod
    def of(
        cls, lobby: Lobby, view: dict[str, Any] | None, *, version: int | None = None
    ) -> GameResponse:
        return cls(
            game_id=lobby.game_id,
            kind=lobby.kind,
            status=lobby.status.value,
            visibility=lobby.visibility.value,
            review_visibility=lobby.review_visibility.value,
            seats=_seats(lobby),
            seat_count=lobby.seat_count,
            allow_bots=lobby.allow_bots,
            house_rules=KINDS[lobby.kind].house_rules_json(lobby.config),
            version=version,
            view=view,
        )


class GameSummaryResponse(BaseModel):
    game_id: str
    kind: str
    status: str
    seat: int
    is_my_turn: bool
    #: As on ``GameResponse``. With ``is_my_turn``, it tells one turn from the next.
    version: int | None

    @classmethod
    def of(cls, summary: GameSummary) -> GameSummaryResponse:
        return cls(
            game_id=summary.game_id,
            kind=summary.kind,
            status=summary.status.value,
            seat=summary.seat,
            is_my_turn=summary.is_my_turn,
            version=summary.version,
        )


class GameListResponse(BaseModel):
    games: list[GameSummaryResponse]
    #: The game that was asked after, if it is newer than the caller's.
    changed: GameResponse | None = None


class GameList(StrEnum):
    """Which of a player's games to page through. ``ACTIVE`` is every game that is not finished,
    including one still waiting for players."""

    ACTIVE = "active"
    FINISHED = "finished"


class GameEntryResponse(GameSummaryResponse):
    """A game with enough to recognise it by. All of it is known to everybody at the table, so none
    of it needs to pass through the engine's ``project``."""

    seats: list[SeatResponse]
    seat_count: int
    #: Each side's score. ``None`` until the deal.
    scores: dict[str, int] | None


class GamesPageResponse(BaseModel):
    games: list[GameEntryResponse]
    page: int
    pages: int
    total: int

    @classmethod
    def of(cls, page: GamesPage) -> GamesPageResponse:
        return cls(
            games=[
                GameEntryResponse(
                    **GameSummaryResponse.of(summary).model_dump(),
                    seats=_seats(lobby),
                    seat_count=lobby.seat_count,
                    scores=None if lobby.scores is None else dict(lobby.scores),
                )
                for summary, lobby in page.games
            ],
            page=page.page,
            pages=page.pages,
            total=page.total,
        )


class InvitedGameResponse(GameResponse):
    invited_by: str


class InviteListResponse(BaseModel):
    """ "My pending invites" (DESIGN.md §6). Reuses ``GameResponse`` rather than a parallel shape -
    every listed invite is exactly a lobby the caller isn't seated in yet, so ``view`` is always
    ``None`` on each entry."""

    games: list[InvitedGameResponse]


class OpenGamesResponse(BaseModel):
    """The public-tables browse (DESIGN.md §6, §4.1). Same reuse as ``InviteListResponse``: every
    row is a public ``WAITING`` lobby, so ``view`` is always ``None``."""

    games: list[GameResponse]
