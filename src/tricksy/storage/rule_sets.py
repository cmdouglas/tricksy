"""Saved house-rule sets (ROADMAP.md 2.7.1, DESIGN.md §5.1).

A player may keep named ``HouseRules`` values under their own account and name one when creating a
game, so a group that plays the same way every week does not retype its rules every table. This is
a convenience layer on top of the house-rules model and changes nothing about it: a saved set is
exactly a ``HouseRules``, stored with the same codec ``META.config`` uses.

One item type, in the same single table as everything else (DESIGN.md §4.1):

``PLAYER#<id> / RULESET#<ruleSetId>``
    A display name plus the encoded rules. Lives under the owning player's partition, so a
    ``rule_set_id`` belonging to somebody else is simply not found - access control needs no check
    of its own.

**Applying a set copies it.** Nothing here enforces that; it falls out of
``tricksy.storage.lobby.create_pending_game`` writing ``META.config`` from the resolved
``HouseRules`` value rather than a reference to this item, so a game's rules survive a later edit
or delete of the set it was created from (DESIGN.md §5.1) - a guarantee proved at the API layer,
where a game is actually created from a saved set.

**Validated on save**, through the same check by the game's engine that guards game creation - the
reasoning matches the lobby's: an incoherent set that only fails at
the table is a trap saved weeks earlier and since forgotten.

**The id is opaque and the display name is not unique.** Same argument as ``PlayerId`` (DESIGN.md
§12): keying on the name would make renaming a delete-and-recreate. A player keeps a handful of
these, so duplicate names are a cosmetic matter for the client to warn about, not a correctness one
worth a uniqueness-reservation item.

**Every player also has the prebuilt sets**, which are in the code rather than the table. They read
like any other, but nobody can change or delete them.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, Final

from botocore.exceptions import ClientError

from tricksy.games.ids import PlayerId
from tricksy.games.registry import DEFAULT_KIND, ENGINES

from ._dynamo import as_text, from_dynamo
from ._ids import typeable_token
from .codecs import CODECS
from .errors import RuleSetNotFound, RuleSetReadOnly

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.service_resource import Table

_RULE_SET_ID_BYTES: Final = 12


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _player_pk(player_id: PlayerId) -> str:
    return f"PLAYER#{player_id}"


def _rule_set_sk(rule_set_id: str) -> str:
    return f"RULESET#{rule_set_id}"


@dataclass(frozen=True, slots=True)
class RuleSet:
    """One saved rule set.

    ``kind`` says which game's rules these are, so a set can never be applied to a table of a
    different game - the check lives in the API's game-creation handler, where both are in scope
    (DESIGN.md §11).
    """

    rule_set_id: str
    name: str
    kind: str
    rules: Any
    #: ``None`` for a prebuilt set, which nobody created.
    created_at: str | None


#: In the order to list them. A saved set's id is random and far longer, so never one of these.
PREBUILT: Final = tuple(
    RuleSet(prebuilt.rule_set_id, prebuilt.name, kind, prebuilt.rules, None)
    for kind, engine in ENGINES.items()
    for prebuilt in engine.PREBUILT_RULES
)
_PREBUILT_BY_ID: Final = {rule_set.rule_set_id: rule_set for rule_set in PREBUILT}


def _refuse_prebuilt(rule_set_id: str) -> None:
    if rule_set_id in _PREBUILT_BY_ID:
        raise RuleSetReadOnly(rule_set_id)


def _rule_set_from_item(item: Mapping[str, Any]) -> RuleSet:
    normalized = from_dynamo(item)
    kind = as_text(normalized.get("kind", DEFAULT_KIND))
    return RuleSet(
        rule_set_id=as_text(normalized["rule_set_id"]),
        name=as_text(normalized["name"]),
        kind=kind,
        rules=CODECS[kind].decode_house_rules(normalized["rules"]),
        created_at=as_text(normalized["created_at"]),
    )


def create_rule_set(
    table: Table,
    player_id: PlayerId,
    name: str,
    rules: Any,
    *,
    kind: str = DEFAULT_KIND,
    now: Callable[[], datetime] = _utcnow,
) -> RuleSet:
    """Saves a named rule set under ``player_id``.

    Validates ``rules`` here, through the same check ``new_game`` runs, rather than deferring to
    the moment a game is created from it - see the module docstring.
    """
    ENGINES[kind].validate_house_rules(rules)
    rule_set_id = typeable_token(_RULE_SET_ID_BYTES)
    timestamp = now().isoformat()
    table.put_item(
        Item={
            "PK": _player_pk(player_id),
            "SK": _rule_set_sk(rule_set_id),
            "rule_set_id": rule_set_id,
            "name": name,
            "kind": kind,
            "rules": CODECS[kind].encode_house_rules(rules),
            "created_at": timestamp,
        },
        ConditionExpression="attribute_not_exists(SK)",
    )
    return RuleSet(rule_set_id=rule_set_id, name=name, kind=kind, rules=rules, created_at=timestamp)


def get_rule_set(table: Table, player_id: PlayerId, rule_set_id: str) -> RuleSet:
    """Raises :class:`.errors.RuleSetNotFound` if ``player_id`` holds no such set and it is not a
    prebuilt one."""
    if rule_set_id in _PREBUILT_BY_ID:
        return _PREBUILT_BY_ID[rule_set_id]
    # Consistent, so that a table started just after a change is played by the new rules.
    item = table.get_item(
        Key={"PK": _player_pk(player_id), "SK": _rule_set_sk(rule_set_id)}, ConsistentRead=True
    ).get("Item")
    if item is None:
        raise RuleSetNotFound(rule_set_id)
    return _rule_set_from_item(item)


def list_rule_sets(table: Table, player_id: PlayerId) -> tuple[RuleSet, ...]:
    """The prebuilt sets, then every set ``player_id`` has saved, newest first."""
    response = table.query(
        ConsistentRead=True,
        KeyConditionExpression="PK = :pk AND begins_with(SK, :prefix)",
        ExpressionAttributeValues={":pk": _player_pk(player_id), ":prefix": "RULESET#"},
    )
    sets = [_rule_set_from_item(item) for item in response.get("Items", ())]
    return (*PREBUILT, *sorted(sets, key=lambda s: s.created_at or "", reverse=True))


def update_rule_set(
    table: Table,
    player_id: PlayerId,
    rule_set_id: str,
    name: str,
    rules: Any,
    *,
    kind: str = DEFAULT_KIND,
) -> RuleSet:
    """Replaces ``rule_set_id``'s name and rules wholesale. ``kind`` is the one it was saved with,
    which never changes.

    Conditioned on the item already existing, so editing something already deleted is an error
    rather than a resurrection. Does not touch any game already created from this set - see the
    module docstring's copy-not-reference guarantee.
    """
    _refuse_prebuilt(rule_set_id)
    ENGINES[kind].validate_house_rules(rules)
    try:
        table.update_item(
            Key={"PK": _player_pk(player_id), "SK": _rule_set_sk(rule_set_id)},
            UpdateExpression="SET #name = :name, #rules = :rules",
            ConditionExpression="attribute_exists(SK)",
            ExpressionAttributeNames={"#name": "name", "#rules": "rules"},
            ExpressionAttributeValues={
                ":name": name,
                ":rules": CODECS[kind].encode_house_rules(rules),
            },
        )
    except ClientError as exc:
        if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
            raise RuleSetNotFound(rule_set_id) from exc
        raise
    return get_rule_set(table, player_id, rule_set_id)


def delete_rule_set(table: Table, player_id: PlayerId, rule_set_id: str) -> None:
    """Deletes a saved set. Idempotent, like ``accounts.revoke_token``: deleting one already gone
    is a no-op rather than an error."""
    _refuse_prebuilt(rule_set_id)
    table.delete_item(Key={"PK": _player_pk(player_id), "SK": _rule_set_sk(rule_set_id)})
