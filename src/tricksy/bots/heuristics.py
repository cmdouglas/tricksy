"""Quick, sensible play from one hand and the public table.

These fill all four seats in the imagined hands behind a sampled decision (DESIGN.md §13.2), where
each is called thousands of times a turn. They only need to be plausible: sampling finds the good
move by comparing outcomes, and is measurably better than the heuristic it is built on.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Final

from .simulator import Policy, Table
from .tiles import ALL_TILES, COUNTS, tiles_in


def standard(table: Table, hand: int) -> int:
    """Play for points: draw trump, cash what cannot be beaten, give count to a partner who is
    winning and as little as possible to an opponent who is."""
    if table.lead is None:
        return _lead(table, hand)
    return _follow(table, hand)


def _lead(table: Table, hand: int) -> int:
    rules = table.rules
    hidden = ALL_TILES & ~table.played & ~hand
    my_trumps = hand & rules.trumps
    their_trumps = hidden & rules.trumps

    if my_trumps and their_trumps and table.to_act % 2 == rules.declarer % 2:
        strength = {t: -rules.leads[t].beaten_by[t].bit_count() for t in tiles_in(my_trumps)}
        best = max(strength, key=strength.__getitem__)
        if not rules.leads[best].beaten_by[best] & hidden:
            return best
        if len(strength) >= 3:
            # Somebody has a higher one. Make them spend it on the trump we will miss least.
            return min(strength, key=lambda t: (COUNTS[t], strength[t]))

    # Tiles nobody can beat by following suit. One can still be trumped, but there is no better
    # moment to lead it. Trumps are kept back unless they are all there is.
    winners = [
        tile
        for tile in tiles_in(hand)
        if not rules.leads[tile].beaten_by[tile] & rules.leads[tile].follow & hidden
    ]
    if winners:
        return max(winners, key=lambda t: (not my_trumps >> t & 1, COUNTS[t]))
    return min(tiles_in(hand), key=lambda t: (COUNTS[t], my_trumps >> t & 1))


def _follow(table: Table, hand: int) -> int:
    lead = table.lead
    assert lead is not None
    legal = tiles_in(hand & lead.follow or hand)
    if len(legal) == 1:
        return legal[0]

    beaten_by = lead.beaten_by
    hidden = ALL_TILES & ~table.played & ~hand
    is_last = table.plays_in_trick == table.rules.trick_size - 1
    threats = beaten_by[table.best_tile]

    if table.best_seat % 2 == table.to_act % 2:
        if is_last or not threats & hidden:
            # The trick is ours: give it count, and otherwise throw away the weakest tile.
            return max(legal, key=lambda t: (COUNTS[t], beaten_by[t].bit_count()))
    else:
        winning = [tile for tile in legal if threats >> tile & 1]
        if winning and is_last:
            return max(winning, key=lambda t: (COUNTS[t], beaten_by[t].bit_count()))
        if winning:
            return min(winning, key=lambda t: beaten_by[t].bit_count())
    return min(legal, key=lambda t: (COUNTS[t], -beaten_by[t].bit_count()))


def lose_every_trick(table: Table, hand: int) -> int:
    """Play nello. The declarer ducks under everything and sheds its dangerous tiles while it can;
    the defenders stay low too, so that the declarer is the one left holding the trick."""
    rules = table.rules
    hidden = ALL_TILES & ~table.played & ~hand

    def danger(tile: int) -> tuple[int, int]:
        """How likely a tile is to win if led: how many could go under it, less how many over."""
        lead = rules.leads[tile]
        followers = lead.follow & hidden
        over = (followers & lead.beaten_by[tile]).bit_count()
        return followers.bit_count() - 2 * over, -over

    if table.lead is None:
        return min(tiles_in(hand), key=danger)

    legal = tiles_in(hand & table.lead.follow or hand)
    beaten_by = table.lead.beaten_by
    winning = [tile for tile in legal if beaten_by[table.best_tile] >> tile & 1]
    under = [tile for tile in legal if tile not in winning]
    is_last = table.plays_in_trick == rules.trick_size - 1
    if under:
        # Nothing here can win, so get rid of whatever would be the most trouble later.
        return max(under, key=lambda t: (-beaten_by[t].bit_count(), danger(t)))
    if is_last:
        return max(winning, key=danger)
    # Forced over the top. Leave as much room as possible for somebody to go higher.
    return max(winning, key=lambda t: (beaten_by[t] & hidden).bit_count())


def play_in_order(table: Table, hand: int) -> int:
    """Play sevens. The rules leave nothing to choose but which of several equally close tiles goes
    first, and that changes nothing."""
    return table.legal_plays(hand)[0]


#: How each contract is played inside the imagined hands. A plunge or splash is an ordinary trump
#: hand that has to take everything.
PLAYOUTS: Final[Mapping[str, Policy]] = {
    "standard": standard,
    "nello": lose_every_trick,
    "nello_low": lose_every_trick,
    "sevens": play_in_order,
    "plunge": standard,
    "splash": standard,
}
