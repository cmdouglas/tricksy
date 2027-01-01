"""What one seat knows about the hidden cards, read from its projected view.

This is the bot's only door into a game in progress, as in 42. It takes ``project()``'s output,
never a ``GameState``, so everything downstream is limited to what a person in that seat could work
out:

- cards already played, and its own, are not in anybody else's hand;
- each seat holds thirteen cards less the ones it has played;
- a seat that did not follow suit has none of it left, and one that led a spade before they were
  broken had nothing else.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from tricksy.games.spades.house_rules import HouseRules
from tricksy.games.spades.state import TRICKS_PER_HAND

from ..sampler import SEATS, Knowledge
from .cards import ALL_CARDS, deck_named
from .simulator import Table


def read_view(view: Mapping[str, Any], config: HouseRules) -> tuple[Table, Knowledge, list[int]]:
    """The table, what the view's own seat can work out, and what each seat has played. The bids of
    seats still to bid are given as -1. A hand the seat may not see yet counts as empty, so all the
    cards are unseen. Raises ``ValueError`` when there is no hand in progress."""
    if view["hand"] is None and not view["hand_is_hidden"]:
        raise ValueError("there is no hand in progress to know anything about")
    deck = deck_named(config.deck)
    bids = [-1] * SEATS
    for bid in view["bids"]:
        bids[bid["seat"]] = bid["tricks"]

    tricks = (*view["completed_tricks"], view["current_trick"])
    if tricks[0]["plays"]:
        leader = tricks[0]["plays"][0]["seat"]
    elif view["phase"] == "PLAYING":
        leader = view["to_act"]
    else:
        # Nobody knows yet who holds the lowest club, if that is what leads.
        leader = (view["dealer"] + 1) % SEATS
    table = Table(deck, leader, bids, deck.lowest_club if config.lowest_club_leads else 0)
    played_by, ruled_out = [0] * SEATS, [0] * SEATS
    for trick in tricks:
        for play in trick["plays"]:
            card, seat = deck.number_of(play["card"]), play["seat"]
            assert seat == table.to_act, "the table fell out of step with the view"
            if table.led:
                if not table.led >> card & 1:
                    ruled_out[seat] |= table.led
            elif not table.broken and deck.spades >> card & 1:
                ruled_out[seat] |= ALL_CARDS & ~deck.spades
            table.play(card)
            played_by[seat] |= 1 << card

    hand = deck.mask_of(view["hand"] or ())
    knowledge = Knowledge(
        seat=view["seat"],
        hand=hand,
        unseen=ALL_CARDS & ~table.played & ~hand,
        sizes=tuple(TRICKS_PER_HAND - mask.bit_count() for mask in played_by),
        ruled_out=tuple(ruled_out),
    )
    return table, knowledge, played_by
