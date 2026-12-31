"""The HTTP surface (ROADMAP.md 2.4, DESIGN.md §6).

Every handler here is thin by design: it authenticates, converts a request body into a move of the
table's game, and hands off. All the deciding happens below it - the engine says whether a move is
legal, the repository says whether the write won its race, and ``project`` says what the caller
may see. Nothing in this module reimplements any of that, and no handler reaches into
a game's state to build a response.

``_submit`` is the whole of the move endpoint, and is worth reading first.
"""

from __future__ import annotations

import logging
from contextlib import suppress
from random import Random
from typing import TYPE_CHECKING, Annotated, Any

from fastapi import Body, FastAPI, Query, Response, status

from tricksy.bots import BOTS
from tricksy.games.errors import RulesError
from tricksy.games.ids import GameId, PlayerId
from tricksy.games.registry import DEFAULT_KIND, ENGINES
from tricksy.notifications import render_password_reset, render_verify_contact, web_url
from tricksy.storage.accounts import (
    ContactChannel,
    Player,
    add_contact,
    authenticate,
    begin_password_reset,
    begin_verification,
    complete_password_reset,
    complete_verification,
    create_player,
    get_player,
    hash_token,
    issue_token,
    list_tokens,
    player_for_username,
    remove_contact,
    revoke_token,
    search_players,
    set_contact_notify,
)
from tricksy.storage.bots import list_bots
from tricksy.storage.errors import (
    AlreadySeated,
    BotsNotAllowed,
    GameAlreadyExists,
    GameNotFound,
    GameNotJoinable,
    NoBotAvailable,
    PlayerNotFound,
    StorageError,
    VersionConflict,
)
from tricksy.storage.invites import (
    find_invite,
    invite_player,
    list_invites_for_game,
    list_invites_for_player,
    revoke_invite,
)
from tricksy.storage.lobby import (
    Lobby,
    ReviewVisibility,
    Visibility,
    create_pending_game,
    get_lobby,
    join_seat,
    list_games_for_player,
    list_open_games,
    new_game_code,
    page_of_games,
)
from tricksy.storage.repository import GameStatus, append, find_request, get_state, list_events
from tricksy.storage.rule_sets import (
    create_rule_set,
    delete_rule_set,
    get_rule_set,
    list_rule_sets,
    update_rule_set,
)

from .deps import (
    BearerToken,
    CurrentPlayer,
    EmailSenderDep,
    IdempotencyKey,
    TableDep,
    clear_session_cookie,
    set_session_cookie,
)
from .errors import (
    ApiError,
    install_error_handlers,
    invalid_request,
    not_a_player,
    not_started,
    review_is_private,
)
from .kinds import KINDS
from .schemas import (
    AddBotRequest,
    ContactChannelModel,
    ContactListResponse,
    ContactResponse,
    CreateGameRequest,
    DeviceResponse,
    FoundPlayerResponse,
    GameInvitesResponse,
    GameKind,
    GameList,
    GameListResponse,
    GameResponse,
    GamesPageResponse,
    GameSummaryResponse,
    InvitedGameResponse,
    InvitedPlayerResponse,
    InviteListResponse,
    InviteRequest,
    InviteResponse,
    JoinGameRequest,
    NewRuleSetRequest,
    OpenGamesResponse,
    PasswordResetConfirmRequest,
    PasswordResetRequest,
    PlayerResponse,
    PlayerSearchResponse,
    RegisterRequest,
    ReviewResponse,
    RuleSetListResponse,
    RuleSetRequest,
    RuleSetResponse,
    SetContactNotifyRequest,
    SignedInResponse,
    SignInRequest,
    TokenResponse,
    VerifyContactRequest,
)

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.service_resource import Table

_log = logging.getLogger(__name__)

app = FastAPI(
    title="Tricksy",
    summary="Server-authoritative asynchronous trick-taking games: Texas 42 and spades.",
    version="0.1.0",
)
install_error_handlers(app, [each for kind in KINDS.values() for each in kind.REJECTIONS])


#: How many times to retry a game-code collision before giving up. Collisions are ~1 in 730
#: million, so any number above one is really guarding against a pathological RNG rather than
#: expected contention.
_CODE_ATTEMPTS = 5

#: DESIGN.md §6 lists no query parameters for the open-games browse, so this is a fixed cap
#: rather than a client-tunable one.
_OPEN_GAMES_LIMIT = 50

#: How many names a search for a player offers.
_PLAYERS_FOUND = 8


def _contact(player: Player, address: str) -> ContactChannel:
    """The one channel a contact-mutating handler just touched, picked back out of the ``Player``
    those functions return, so the response can echo it without a second read."""
    return next(c for c in player.contacts if c.address == address)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


# --------------------------------------------------------------------------- players & sessions


@app.post("/players", status_code=status.HTTP_201_CREATED)
def register(table: TableDep, body: RegisterRequest) -> TokenResponse:
    """Creates an account and signs in the device that created it, so registering takes one
    round trip rather than two."""
    player = create_player(
        table,
        body.username,
        body.password,
        [contact.to_domain() for contact in body.contacts],
    )
    token = issue_token(table, player.player_id, body.device_label)
    return TokenResponse(player_id=player.player_id, username=player.username, token=token)


@app.post("/sessions", status_code=status.HTTP_201_CREATED)
def sign_in(table: TableDep, body: SignInRequest) -> TokenResponse:
    """Signs in one device. Each call mints a new token, so signing in on a phone leaves any
    other device signed in (DESIGN.md §6.1)."""
    player_id = authenticate(table, body.username, body.password)
    token = issue_token(table, player_id, body.device_label)
    player = get_player(table, player_id)
    return TokenResponse(player_id=player_id, username=player.username, token=token)


@app.delete("/sessions/current", status_code=status.HTTP_204_NO_CONTENT)
def sign_out(
    table: TableDep, player_id: CurrentPlayer, token: BearerToken, response: Response
) -> None:
    """Revokes the token this request arrived with, and only that one, so signing out on one
    device leaves the others alone."""
    revoke_token(table, player_id, hash_token(token))
    clear_session_cookie(response)


@app.post("/web/players", status_code=status.HTTP_201_CREATED)
def register_in_browser(
    table: TableDep, body: RegisterRequest, response: Response
) -> SignedInResponse:
    """:func:`register`, with the token in a cookie rather than the response (DESIGN.md §6.1)."""
    return _into_cookie(register(table, body), response)


@app.post("/web/sessions", status_code=status.HTTP_201_CREATED)
def sign_in_in_browser(
    table: TableDep, body: SignInRequest, response: Response
) -> SignedInResponse:
    """:func:`sign_in`, likewise."""
    return _into_cookie(sign_in(table, body), response)


def _into_cookie(signed_in: TokenResponse, response: Response) -> SignedInResponse:
    set_session_cookie(response, signed_in.token)
    return SignedInResponse(player_id=signed_in.player_id, username=signed_in.username)


@app.get("/players/me")
def me(table: TableDep, player_id: CurrentPlayer) -> PlayerResponse:
    player = get_player(table, player_id)
    devices = [
        DeviceResponse(
            token_hash=d.token_hash,
            label=d.label,
            created_at=d.created_at,
            last_used_at=d.last_used_at,
        )
        for d in list_tokens(table, player_id)
    ]
    return PlayerResponse.of(player, devices)


@app.post("/players/me/contacts", status_code=status.HTTP_201_CREATED)
def add_contact_channel(
    table: TableDep, player_id: CurrentPlayer, body: ContactChannelModel
) -> ContactResponse:
    player = add_contact(table, player_id, body.kind, body.address)
    return ContactResponse.of(_contact(player, body.address))


@app.get("/players/me/contacts")
def list_contact_channels(table: TableDep, player_id: CurrentPlayer) -> ContactListResponse:
    player = get_player(table, player_id)
    return ContactListResponse(contacts=[ContactResponse.of(c) for c in player.contacts])


@app.patch("/players/me/contacts/{address}")
def mute_contact_channel(
    table: TableDep, player_id: CurrentPlayer, address: str, body: SetContactNotifyRequest
) -> ContactResponse:
    player = set_contact_notify(table, player_id, address, body.notify)
    return ContactResponse.of(_contact(player, address))


@app.delete("/players/me/contacts/{address}", status_code=status.HTTP_204_NO_CONTENT)
def remove_contact_channel(table: TableDep, player_id: CurrentPlayer, address: str) -> None:
    remove_contact(table, player_id, address)


@app.post("/players/me/contacts/{address}/verification", status_code=status.HTTP_202_ACCEPTED)
def begin_contact_verification(
    table: TableDep, player_id: CurrentPlayer, address: str, sender: EmailSenderDep
) -> None:
    """Mails a single-use token to ``address`` (DESIGN.md §6.1). This is the one place the API
    layer sends an email itself, rather than through the Streams-driven notifier (ROADMAP.md
    4.5): verification has to happen synchronously, since the token it mails is the only proof
    the player is told to redeem."""
    token = begin_verification(table, player_id, address)
    subject, body = render_verify_contact(
        {"address": address, "token": token, "web_url": web_url()}
    )
    sender.send(address, subject, body)


@app.post("/contacts/verify", status_code=status.HTTP_204_NO_CONTENT)
def verify_contact(table: TableDep, body: VerifyContactRequest) -> None:
    """Deliberately takes no bearer token: the token in the body is itself the credential
    (DESIGN.md §6.1), and it arrives in an email the player may open on a device that has never
    signed in."""
    complete_verification(table, body.token)


@app.post("/password-resets", status_code=status.HTTP_202_ACCEPTED)
def request_password_reset(
    table: TableDep, sender: EmailSenderDep, body: PasswordResetRequest
) -> None:
    """Always answers ``202``, whether or not ``username`` exists or has a verified channel
    (DESIGN.md §6.1) - the same refusal to distinguish cases that sign-in already makes. Mails
    the first **verified** email contact, since an unverified address may belong to someone
    other than the account owner - and only one, so a mid-flight send failure can never leave
    the caller with a raised exception after a token has already reached some, but not all, of a
    multi-contact player's addresses.

    This is not fully timing-safe: unlike ``authenticate``'s constant-time dummy hash, a request
    for an unknown username returns after one read while a real one does more work (a further
    read, minting a token, and a synchronous email send), so response latency alone is a
    residual, low-severity username-existence signal. Closing it fully would mean queuing the
    send instead of making it inline, which is more machinery than this endpoint's risk profile
    currently justifies.
    """
    try:
        player_id = player_for_username(table, body.username)
    except PlayerNotFound:
        return
    player = get_player(table, player_id)
    verified = next((c for c in player.contacts if c.kind == "email" and c.verified), None)
    if verified is None:
        return
    token = begin_password_reset(table, player_id)
    subject, body_text = render_password_reset({"token": token, "web_url": web_url()})
    try:
        sender.send(verified.address, subject, body_text)
    except Exception:
        # An error here would tell anybody who asks that this account exists.
        _log.exception("could not send a password reset")


@app.post("/password-resets/confirm", status_code=status.HTTP_204_NO_CONTENT)
def confirm_password_reset(table: TableDep, body: PasswordResetConfirmRequest) -> None:
    """Deliberately takes no bearer token, the same reason ``verify_contact`` doesn't: the token in
    the body is itself the credential. Setting the new password and revoking every device both
    happen inside :func:`~tricksy.storage.accounts.complete_password_reset` (DESIGN.md §6.1)."""
    complete_password_reset(table, body.token, body.new_password)


@app.get("/players")
def find_players(
    table: TableDep,
    player_id: CurrentPlayer,
    search: Annotated[str, Query(min_length=2, max_length=32)],
) -> PlayerSearchResponse:
    """Other people whose username starts with ``search``, for choosing somebody to invite. No bots,
    and only a few: anybody looking for one person can type more of their name."""
    found = search_players(table, search, limit=_PLAYERS_FOUND + 1)
    others = [player for player in found if player.player_id != player_id][:_PLAYERS_FOUND]
    return PlayerSearchResponse(
        players=[FoundPlayerResponse(player_id=p.player_id, username=p.username) for p in others]
    )


@app.get("/players/me/games")
def my_games(
    table: TableDep,
    player_id: CurrentPlayer,
    watching: GameId | None = None,
    version: int | None = None,
) -> GameListResponse:
    """Every game the caller is in. A page showing one of them can ask for that one too, saying
    which ``version`` it has, and gets it only if there is a newer one. So one small request,
    repeated, keeps up with everything."""
    games = list_games_for_player(table, player_id)
    changed = None
    if watching is not None:
        latest = next((g.version for g in games if g.game_id == watching), None)
        # A table that is still filling has no version, so there is no telling whether it is new.
        if latest is None or version is None or latest > version:
            # Refused if it filled up without them, say. The list is still wanted, and reading the
            # game by itself says why not.
            with suppress(ApiError, GameNotFound):
                changed = read_game(table, player_id, watching)
    return GameListResponse(games=[GameSummaryResponse.of(s) for s in games], changed=changed)


@app.get("/players/me/games/{which}")
def page_of_my_games(
    table: TableDep,
    player_id: CurrentPlayer,
    which: GameList,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=50)] = 10,
) -> GamesPageResponse:
    return GamesPageResponse.of(
        page_of_games(table, player_id, finished=which is GameList.FINISHED, page=page, size=size)
    )


# -------------------------------------------------------------------------------------- rule sets


@app.get("/house-rules")
def house_rules_choices(player_id: CurrentPlayer, kind: GameKind = DEFAULT_KIND) -> dict[str, Any]:
    """What a rule set may say. The answer has a shape of its own for each game."""
    return KINDS[kind].house_rules_choices()


@app.post("/players/me/rule-sets", status_code=status.HTTP_201_CREATED)
def save_rule_set(
    table: TableDep, player_id: CurrentPlayer, body: NewRuleSetRequest
) -> RuleSetResponse:
    rules = KINDS[body.kind].parse_house_rules(body.house_rules)
    rule_set = create_rule_set(table, player_id, body.name, rules, kind=body.kind)
    return RuleSetResponse.of(rule_set)


@app.get("/players/me/rule-sets")
def my_rule_sets(table: TableDep, player_id: CurrentPlayer) -> RuleSetListResponse:
    return RuleSetListResponse(
        rule_sets=[RuleSetResponse.of(rs) for rs in list_rule_sets(table, player_id)]
    )


@app.get("/players/me/rule-sets/{rule_set_id}")
def read_rule_set(table: TableDep, player_id: CurrentPlayer, rule_set_id: str) -> RuleSetResponse:
    return RuleSetResponse.of(get_rule_set(table, player_id, rule_set_id))


@app.put("/players/me/rule-sets/{rule_set_id}")
def replace_rule_set(
    table: TableDep, player_id: CurrentPlayer, rule_set_id: str, body: RuleSetRequest
) -> RuleSetResponse:
    kind = get_rule_set(table, player_id, rule_set_id).kind
    rules = KINDS[kind].parse_house_rules(body.house_rules)
    rule_set = update_rule_set(table, player_id, rule_set_id, body.name, rules, kind=kind)
    return RuleSetResponse.of(rule_set)


@app.delete("/players/me/rule-sets/{rule_set_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_rule_set(table: TableDep, player_id: CurrentPlayer, rule_set_id: str) -> None:
    delete_rule_set(table, player_id, rule_set_id)


# ------------------------------------------------------------------------------ game lifecycle


@app.post("/games", status_code=status.HTTP_201_CREATED)
def create_game(table: TableDep, player_id: CurrentPlayer, body: CreateGameRequest) -> GameResponse:
    """Opens a lobby with the caller seated. The returned ``game_id`` is the join code others
    need (DESIGN.md §4.1)."""
    config = _resolve_house_rules(table, player_id, body)
    username = get_player(table, player_id).username
    # Looked up first, so that a name nobody has leaves no table behind.
    invitees = [_person_to_invite(table, name) for name in body.invites]
    if any(invitee.player_id == player_id for invitee in invitees):
        raise invalid_request("you have a seat already, so you cannot be invited")

    for _ in range(_CODE_ATTEMPTS):
        try:
            lobby = create_pending_game(
                table,
                new_game_code(),
                player_id,
                username,
                body.seat,
                config,
                kind=body.kind,
                visibility=Visibility(body.visibility),
                review_visibility=(
                    None
                    if body.review_visibility is None
                    else ReviewVisibility(body.review_visibility)
                ),
                # One in a game it cannot play would hold up everybody else.
                allow_bots=body.allow_bots and body.kind in BOTS,
            )
        except GameAlreadyExists:
            continue
        for invitee in invitees:
            invite_player(
                table,
                lobby.game_id,
                invitee.player_id,
                invitee.username,
                inviter_username=username,
            )
        return _game_response(table, lobby, player_id)
    raise RuntimeError("could not allocate an unused game code")


@app.post("/games/{game_id}/join")
def join_game(
    table: TableDep, player_id: CurrentPlayer, game_id: GameId, body: JoinGameRequest
) -> GameResponse:
    """Takes a seat. The join that fills the fourth seat deals the first hand, so this is where
    a game usually becomes playable."""
    player = get_player(table, player_id)
    lobby = join_seat(
        table, game_id, player_id, player.username, body.seat, is_bot=player.is_bot, rng=Random()
    )
    return _game_response(table, lobby, player_id)


@app.post("/games/{game_id}/bots", status_code=status.HTTP_201_CREATED)
def add_bot(
    table: TableDep, player_id: CurrentPlayer, game_id: GameId, body: AddBotRequest
) -> GameResponse:
    """Seats a bot. Any seated player may, exactly as any seated player may invite (DESIGN.md
    §13.4). Filling the last seat deals, as it does for anybody.

    An invite-only table is no obstacle: whoever is asking could have invited the bot, so that is
    what this does, and ``join_seat`` needs no exception for bots.
    """
    lobby = get_lobby(table, game_id)
    _require_seat(lobby, player_id)
    if not lobby.allow_bots:
        raise BotsNotAllowed(game_id)
    if lobby.status is not GameStatus.WAITING:
        raise GameNotJoinable(game_id, lobby.status.value)

    for bot in list_bots(table):
        if lobby.seat_of(bot.player_id) is not None:
            continue
        if lobby.visibility is Visibility.INVITE_ONLY:
            inviter = get_player(table, player_id).username
            invite_player(table, game_id, bot.player_id, bot.username, inviter_username=inviter)
        try:
            lobby = join_seat(
                table, game_id, bot.player_id, bot.username, body.seat, is_bot=True, rng=Random()
            )
        except AlreadySeated:
            # Somebody else added this one a moment ago, to another seat. The next will do.
            revoke_invite(table, game_id, bot.player_id)
            continue
        except StorageError:
            revoke_invite(table, game_id, bot.player_id)
            raise
        return _game_response(table, lobby, player_id)
    raise NoBotAvailable(game_id)


@app.get("/games/open")
def open_games(
    table: TableDep, player_id: CurrentPlayer, kind: GameKind = DEFAULT_KIND
) -> OpenGamesResponse:
    """Public tables of one game still ``WAITING`` with a seat free, newest first (DESIGN.md §4.1,
    §6.2). Filters out the caller's own tables - free, since the ``OpenGames`` GSI already projected
    the seats map, so this needs no extra read per row.

    Registered *before* ``/games/{game_id}`` below: Starlette matches routes in registration
    order, and ``{game_id}`` would otherwise swallow the literal ``open`` path first.
    """
    lobbies = list_open_games(table, kind=kind, limit=_OPEN_GAMES_LIMIT)
    games = [GameResponse.of(lobby, None) for lobby in lobbies if lobby.seat_of(player_id) is None]
    return OpenGamesResponse(games=games)


@app.get("/games/{game_id}")
def read_game(table: TableDep, player_id: CurrentPlayer, game_id: GameId) -> GameResponse:
    """A caller need not be seated to read a lobby: an invitee weighing whether to join, or
    anyone with the code to a public table still filling up, may see the lobby fields (with
    ``view: null``) without taking a seat (DESIGN.md §6.2). Anyone else gets a 403.
    """
    lobby = get_lobby(table, game_id)
    if lobby.seat_of(player_id) is None:
        publicly_visible = lobby.visibility is Visibility.PUBLIC and lobby.status is (
            GameStatus.WAITING
        )
        if not publicly_visible and not find_invite(table, game_id, player_id):
            raise not_a_player(game_id)
    return _game_response(table, lobby, player_id)


@app.get("/games/{game_id}/review")
def review_game(table: TableDep, player_id: CurrentPlayer, game_id: GameId) -> ReviewResponse:
    """Everybody's hands, once the game is over, for any signed-in player who has its code, or only
    for those who played if the table said so. ``review`` is what refuses before it is over."""
    lobby = get_lobby(table, game_id)
    if lobby.review_visibility is ReviewVisibility.PRIVATE and lobby.seat_of(player_id) is None:
        raise review_is_private(game_id)
    if lobby.status is GameStatus.WAITING:
        raise not_started(game_id)
    state = get_state(table, game_id).state
    events = list_events(table, game_id, kind=lobby.kind)
    return ReviewResponse.of(lobby, ENGINES[lobby.kind].review(state, events))


# -------------------------------------------------------------------------------------- invites


@app.post("/games/{game_id}/invites", status_code=status.HTTP_201_CREATED)
def create_invite(
    table: TableDep, player_id: CurrentPlayer, game_id: GameId, body: InviteRequest
) -> InviteResponse:
    """Any seated player may invite - there is no host role (DESIGN.md §6.2)."""
    lobby = get_lobby(table, game_id)
    _require_seat(lobby, player_id)
    if lobby.status is not GameStatus.WAITING:
        raise GameNotJoinable(game_id, lobby.status.value)
    invitee = _person_to_invite(table, body.username)
    seat = lobby.seat_of(invitee.player_id)
    if seat is not None:
        raise AlreadySeated(game_id, seat)
    inviter_seat = lobby.seat_of(player_id)
    assert inviter_seat is not None  # _require_seat already proved this
    invite_player(
        table,
        game_id,
        invitee.player_id,
        invitee.username,
        inviter_username=lobby.seats[inviter_seat].username,
    )
    return InviteResponse(game_id=game_id, player_id=invitee.player_id, username=invitee.username)


def _person_to_invite(table: Table, username: str) -> Player:
    invitee = get_player(table, player_for_username(table, username))
    if invitee.is_bot:
        # It would never answer. Bots take a seat when they are given one.
        raise invalid_request(f"{invitee.username} is a bot - add one to a seat instead")
    return invitee


@app.get("/games/{game_id}/invites")
def game_invites(table: TableDep, player_id: CurrentPlayer, game_id: GameId) -> GameInvitesResponse:
    """Who is currently invited to this table - the host-side counterpart to
    ``GET /players/me/invites`` (DESIGN.md §6.2). Seated players only, the same gate
    ``POST .../invites`` already applies."""
    lobby = get_lobby(table, game_id)
    _require_seat(lobby, player_id)
    invites = [
        InvitedPlayerResponse(player_id=i.player_id, username=i.username, created_at=i.created_at)
        for i in list_invites_for_game(table, game_id)
    ]
    return GameInvitesResponse(invites=invites)


@app.delete("/games/{game_id}/invites/{target_player_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_invite(
    table: TableDep, player_id: CurrentPlayer, game_id: GameId, target_player_id: PlayerId
) -> None:
    """A seated player revokes somebody else's invite, or the invitee declines their own - the
    same delete either way, gated on the caller being one or the other (DESIGN.md §6.2)."""
    lobby = get_lobby(table, game_id)
    if lobby.seat_of(player_id) is None and player_id != target_player_id:
        raise not_a_player(game_id)
    revoke_invite(table, game_id, target_player_id)


@app.get("/players/me/invites")
def my_invites(table: TableDep, player_id: CurrentPlayer) -> InviteListResponse:
    """Enriches each pending invite with a lobby read and drops any game no longer ``WAITING`` -
    a bounded fan-out over a handful of rows in exchange for a list that's never stale
    (ROADMAP.md 2.7.2). ``invites.py`` itself stays a dumb row read."""
    games = []
    for pending in list_invites_for_player(table, player_id):
        try:
            lobby = get_lobby(table, pending.game_id)
        except GameNotFound:
            continue
        if lobby.status is not GameStatus.WAITING:
            continue
        response = GameResponse.of(lobby, None)
        games.append(InvitedGameResponse(**dict(response), invited_by=pending.invited_by))
    return InviteListResponse(games=games)


# ---------------------------------------------------------------------------------------- moves


@app.post("/games/{game_id}/moves")
def submit_move(
    table: TableDep,
    player_id: CurrentPlayer,
    game_id: GameId,
    body: Annotated[Any, Body()],
    request_id: IdempotencyKey,
) -> GameResponse:
    """Any move of any game, discriminated on ``kind`` (DESIGN.md §6).

    One endpoint for all of them because ``_submit`` never inspects the move, so a per-phase URL
    said nothing the body did not. Which bodies are valid depends on the game, so ``_submit`` checks
    the body once it has read the table. The ``kind`` values match the ones ``legal_moves`` reports
    in the projected view, so a client can post back what the server just offered it.
    """
    return _submit(table, game_id, player_id, body, request_id)


# --------------------------------------------------------------------------------------- shared


def _submit(
    table: Table,
    game_id: GameId,
    player_id: PlayerId,
    body: Any,
    request_id: str | None,
) -> GameResponse:
    """Apply one move and persist it. The single write path behind every move.

    Read the current state, let the engine accept or reject the move, turn the accepted move into
    events, and write them conditioned on the version we read. If somebody else wrote in between,
    ``append`` raises ``VersionConflict`` and the client gets a 409 - deliberately with no retry
    here. Contention is not a real scenario in a turn-based game: another player moving first
    means this move is out of turn anyway, and this player submitting twice is what ``request_id``
    absorbs. A retry loop would re-apply a move against a state the client never saw.

    **An idempotency key is checked twice: before, and again on failure.** ``append`` also
    recognises a duplicate ``request_id``, but on its own that is too late to help a real retry -
    by the time a client resends a move whose response it never got, the turn has usually moved
    on, and the engine rejects the move as out-of-turn long before ``append`` sees the marker. So
    the marker is read up front. That check races too, though: two retries in flight at once can
    both miss it, and the loser then fails in the engine. Hence the second look, after a
    rejection. Under an idempotency key a failure only counts if the marker *still* does not
    exist; if it appeared meanwhile, a sibling request applied this exact move and the honest
    answer is the state it produced, not an error.

    Two requests that are genuinely simultaneous can still both find nothing and one can still
    lose - the marker is written by the transaction it is racing. That is as far as this goes
    without a lock, and a client that retries once more will find the marker settled.
    """
    lobby = get_lobby(table, game_id)
    _require_seat(lobby, player_id)
    if lobby.status is GameStatus.WAITING:
        raise not_started(game_id)
    move = KINDS[lobby.kind].parse_move(body, player_id)

    if request_id is not None and find_request(table, game_id, request_id) is not None:
        return _game_response(table, lobby, player_id)

    try:
        stored = get_state(table, game_id)
        engine = ENGINES[stored.kind]
        new_state = engine.apply_move(stored.state, move, rng=Random())
        events = engine.events_for_move(stored.state, move, new_state)
        append(
            table,
            game_id,
            events,
            new_state,
            expected_version=stored.version,
            kind=stored.kind,
            request_id=request_id,
        )
    except (RulesError, VersionConflict):
        if request_id is None or find_request(table, game_id, request_id) is None:
            raise
    return _game_response(table, get_lobby(table, game_id), player_id)


def _resolve_house_rules(table: Table, player_id: PlayerId, body: CreateGameRequest) -> Any:
    """Either a saved set or an inline body, never both (DESIGN.md §5.1).

    ``model_fields_set`` is how "``house_rules`` was sent" is told apart from "``house_rules``
    defaulted": the field has a ``default_factory``, so an absent field and an
    explicitly-sent default value are otherwise indistinguishable on the model itself.

    A saved set's ``kind`` must match the game being created. This is the only place a stored rule
    set meets a table, so it is the only place that can be checked.
    """
    if body.rule_set_id is not None:
        if "house_rules" in body.model_fields_set:
            raise invalid_request("supply either house_rules or rule_set_id, not both")
        rule_set = get_rule_set(table, player_id, body.rule_set_id)
        if rule_set.kind != body.kind:
            raise invalid_request(
                f"rule set {body.rule_set_id!r} is for {rule_set.kind}, not {body.kind}"
            )
        return rule_set.rules
    return KINDS[body.kind].parse_house_rules(body.house_rules)


def _require_seat(lobby: Lobby, player_id: PlayerId) -> None:
    """Nobody sees a game they are not playing in. Spectators are out of scope for the MVP
    (DESIGN.md §2), so seating is the whole of the authorization model."""
    if lobby.seat_of(player_id) is None:
        raise not_a_player(lobby.game_id)


def _game_response(table: Table, lobby: Lobby, player_id: PlayerId) -> GameResponse:
    """A game as ``player_id`` may see it.

    The projected view is present only for a caller who is seated (DESIGN.md §6.2) - replacing the
    older test of whether the game had been dealt, now that a non-seated caller can reach this
    too. ``project`` is still called unconditionally on whatever state exists for a seated caller,
    never bypassed or partially reimplemented - it is the one gate hidden information passes
    through (invariant 5).
    """
    if lobby.seat_of(player_id) is None:
        return GameResponse.of(lobby, None)
    try:
        stored = get_state(table, lobby.game_id)
    except GameNotFound:  # seated, but the game is still waiting for its fourth player
        return GameResponse.of(lobby, None)
    view = ENGINES[stored.kind].project(stored.state, player_id)
    return GameResponse.of(lobby, view, version=stored.version)
