"""Quick, sensible play from one hand and the public table.

These fill all four seats in the imagined hands behind a sampled decision (DESIGN.md §13.2), where
each is called thousands of times a turn. They only need to be plausible: sampling finds the good
move by comparing outcomes, and is measurably better than the heuristic it is built on.
"""

from __future__ import annotations

from .simulator import Table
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
