"""Response data to text (ROADMAP.md 3.3).

Every function here is a pure ``dict -> str``: no HTTP, no ``argparse``, and - like every module
under ``tricksy.cli`` - no import from ``tricksy.games``, ``tricksy.storage`` or boto3 (DESIGN.md
§7). What a game looks like is in :mod:`tricksy.cli.kinds`, with small tables of names that
duplicate the engine's: a CLI that reached for the engine's enums to print "fives" would be a client
a web or chatbot front end couldn't be written the same way as.

The other governing rule is that nothing here derives what the server didn't already say. The legal
moves are ``view["legal_moves"]``, each formatted as the literal command that would submit it. That
is formatting, not rules knowledge.

``--json`` never reaches this module: ``main.py`` prints the raw response body and returns before
any of these functions are called (ROADMAP.md 3.3).
"""

from __future__ import annotations

from typing import Any

from .kinds import kind_named
from .kinds.base import seat_name


def render_game(game: dict[str, Any]) -> str:
    """A ``GameResponse``: the lobby (seats, status, visibility, house rules), plus the full
    table - hand, current trick, whose turn, legal moves as commands - when ``view`` is
    present. ``view`` is ``None`` for a lobby still filling, and for a caller who isn't seated
    (browsing an open game or an invite); render.py doesn't need to know which - it renders the
    same lobby-only block either way."""
    sections = [_render_lobby(game)]
    view = game.get("view")
    if view is not None:
        sections.append(kind_named(game["kind"]).render_view(view))
    return "\n\n".join(sections)


def _render_lobby(game: dict[str, Any]) -> str:
    seats_by_index = {seat["seat"]: seat for seat in game["seats"]}
    view = game.get("view")
    my_seat = view["seat"] if view is not None else None

    lines = [f"Game {game['game_id']} - {game['kind']} - {game['status']} - {game['visibility']}"]
    for seat in range(4):
        entry = seats_by_index.get(seat)
        name = entry["username"] if entry is not None else "(open)"
        suffix = " (you)" if seat == my_seat else ""
        if entry is not None and entry.get("is_bot"):
            suffix = " (bot)"
        lines.append(f"  {(seat_name(seat) + ':'):<7}{name}{suffix}")
    lines.append(f"house rules: {kind_named(game['kind']).render_house_rules(game['house_rules'])}")
    if not game.get("allow_bots", True):
        lines.append("no bots allowed")
    return "\n".join(lines)


def render_games_list(response: dict[str, Any]) -> str:
    games = response["games"]
    if not games:
        return "(no games)"
    lines = []
    for summary in games:
        marker = " *" if summary["is_my_turn"] else ""
        lines.append(
            f"{summary['game_id']}  {summary['kind']}  {summary['status']}  "
            f"{seat_name(summary['seat'])}{marker}"
        )
    return "\n".join(lines)


def render_open_games(response: dict[str, Any]) -> str:
    return _render_lobby_rows(response["games"], empty="(no open games)")


def render_invite_list(response: dict[str, Any]) -> str:
    """The invitee's own pending invites (``InviteListResponse``) - every row is a ``GameResponse``
    with ``view: null``, the same shape :func:`render_open_games` renders."""
    return _render_lobby_rows(response["games"], empty="(no pending invites)")


def _render_lobby_rows(games: list[dict[str, Any]], *, empty: str) -> str:
    if not games:
        return empty
    return "\n\n".join(_render_lobby(game) for game in games)


def render_game_invites(response: dict[str, Any]) -> str:
    """Who is currently invited to a table (``GameInvitesResponse``), the host side of the pair
    :func:`render_invite_list` renders the invitee's side of."""
    invites = response["invites"]
    if not invites:
        return "(no pending invites)"
    return "\n".join(
        f"{invite['username']}  (invited {invite['created_at']})" for invite in invites
    )


def render_rule_set(rule_set: dict[str, Any]) -> str:
    lines = [
        f"{rule_set['name']} ({rule_set['rule_set_id']})",
        "comes with the server" if rule_set["prebuilt"] else f"created: {rule_set['created_at']}",
        f"{rule_set['kind']}: "
        + kind_named(rule_set["kind"]).render_house_rules(rule_set["house_rules"]),
    ]
    return "\n".join(lines)


def render_rule_set_list(response: dict[str, Any]) -> str:
    lines = []
    for rule_set in response["rule_sets"]:
        kind = rule_set["kind"]
        summary = kind_named(kind).summarize_house_rules(rule_set["house_rules"])
        lines.append(f"{rule_set['rule_set_id']}  {rule_set['name']}  {kind}  ({summary})")
    return "\n".join(lines)


def render_token(response: dict[str, Any]) -> str:
    """A ``TokenResponse`` from ``register``/``login`` - the token itself is deliberately not
    printed, since it is already saved to the profile file and printing it would just be another
    way for it to end up in a terminal scrollback or a script's captured output."""
    return f"signed in as {response['username']} ({response['player_id']})"


def _render_contact_line(contact: dict[str, Any]) -> str:
    verified = "verified" if contact["verified"] else "unverified"
    notify = "notifying" if contact["notify"] else "muted"
    return f"{contact['kind']}: {contact['address']} ({verified}, {notify})"


def render_profile(player: dict[str, Any]) -> str:
    lines = [
        f"{player['username']} ({player['player_id']})",
        f"created: {player['created_at']}",
    ]

    contacts = player["contacts"]
    if contacts:
        lines.append("contacts:")
        for contact in contacts:
            lines.append(f"  {_render_contact_line(contact)}")
    else:
        lines.append("contacts: (none)")

    devices = player["devices"]
    if devices:
        lines.append("devices:")
        for device in devices:
            label = device["label"] or "(unlabeled)"
            lines.append(f"  {label}  last used {device['last_used_at']}")
    else:
        lines.append("devices: (none)")

    return "\n".join(lines)


def render_contact(contact: dict[str, Any]) -> str:
    return _render_contact_line(contact)


def render_contact_list(response: dict[str, Any]) -> str:
    contacts = response["contacts"]
    if not contacts:
        return "(no contact channels)"
    return "\n".join(_render_contact_line(c) for c in contacts)
