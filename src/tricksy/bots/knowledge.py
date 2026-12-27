"""What one seat knows about the hidden tiles, read from its projected view.

This is the bot's only door into a game in progress. It takes ``project()``'s output, never a
``GameState``, so everything downstream is limited to what a person in that seat could work out:

- tiles already played, and its own, are not in anybody else's hand;
- each seat holds seven tiles less the ones it has played;
- a seat that did not follow a lead held nothing that would have, and one that played a tile in
  sevens held nothing closer to seven;
- a seat that bid a contract with a doubles requirement held that many when it bid.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from tricksy.games.texas42.contracts import get as get_contract
from tricksy.games.texas42.dominoes import parse
from tricksy.games.texas42.house_rules import HouseRules
from tricksy.games.texas42.scoring import TRICKS_PER_HAND
from tricksy.games.texas42.state import Seat
from tricksy.games.texas42.suits import Suit

from .rules import DECLARED, hand_rules
from .simulator import Table
from .tiles import ALL_TILES, DOUBLES, index_of, mask_of


@dataclass(frozen=True, slots=True)
class Knowledge:
    """Everything one seat can be sure of. The per-seat tuples are indexed by seat, and their entry
    for :attr:`seat` itself is not meaningful."""

    seat: int
    hand: int
    #: Tiles in some other seat's hand.
    unseen: int
    #: How many tiles each seat still holds.
    sizes: tuple[int, ...]
    #: Tiles each seat has shown it does not hold.
    ruled_out: tuple[int, ...]
    #: Fewest doubles each seat can still be holding.
    min_doubles: tuple[int, ...]


def read_view(view: Mapping[str, Any], config: HouseRules) -> tuple[Table | None, Knowledge]:
    """What the view's own seat can see and what it can work out. The table is ``None`` until play
    starts, since an unsettled contract has no rules to play by. Raises ``ValueError`` when there is
    no hand in progress."""
    if view["hand"] is None:
        raise ValueError("there is no hand in progress to know anything about")
    hand = mask_of(parse(text) for text in view["hand"])

    table = None
    played_by, ruled_out = [0] * len(Seat), [0] * len(Seat)
    if view["phase"] == "PLAYING":
        table, played_by, ruled_out = _replay(view, config)

    played = table.played if table is not None else 0
    return table, Knowledge(
        seat=view["seat"],
        hand=hand,
        unseen=ALL_TILES & ~played & ~hand,
        sizes=tuple(TRICKS_PER_HAND - mask.bit_count() for mask in played_by),
        ruled_out=tuple(ruled_out),
        min_doubles=tuple(
            max(0, shown - (mask & DOUBLES).bit_count())
            for shown, mask in zip(_doubles_shown(view, config), played_by, strict=True)
        ),
    )


def _replay(view: Mapping[str, Any], config: HouseRules) -> tuple[Table, list[int], list[int]]:
    """Lay the view's plays back on a fresh table, noting what each seat played and what it showed
    it did not hold."""
    trump = Suit(view["trump"]) if view["trump"] is not None else None
    table = Table(hand_rules(view["contract"], trump, Seat(view["declarer"]), config))
    played_by, ruled_out = [0] * len(Seat), [0] * len(Seat)
    for trick in (*view["completed_tricks"], view["current_trick"]):
        for position, play in enumerate(trick["plays"]):
            tile, seat = index_of(parse(play["domino"])), play["seat"]
            assert seat == table.to_act, "the table fell out of step with the view"
            order = table.rules.lead_order if table.lead is None else table.lead.order
            for group in order:
                if group >> tile & 1:
                    break
                ruled_out[seat] |= group
            declared = position == 0 and trick["declared_suit"] is not None
            table.play(tile + DECLARED if declared else tile)
            played_by[seat] |= 1 << tile
    return table, played_by, ruled_out


def _doubles_shown(view: Mapping[str, Any], config: HouseRules) -> list[int]:
    """The doubles each seat must have been dealt to make the bids it made, or to play the contract
    it named after winning. Read off the contract's
    own options, so this names no contract: one without the option asks for none. A proposal shows
    as much whether it is pending, accepted or declined."""
    shown = [0] * len(Seat)
    pending = [view["pending_bid"]] if view["pending_bid"] is not None else []
    named = {"seat": view["declarer"], "contract": view["contract"]}
    for bid in (*view["bids"], *view["declined_bids"], *pending, named):
        if bid["contract"] is None:
            continue
        defaults = get_contract(bid["contract"]).option_defaults()
        needed = config.options_for(bid["contract"], defaults).get("minimum_doubles", 0)
        assert isinstance(needed, int)
        shown[bid["seat"]] = max(shown[bid["seat"]], needed)
    return shown
