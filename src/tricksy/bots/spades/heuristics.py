"""Quick, sensible play from one hand and the public table.

This fills all four seats in the imagined hands behind a sampled decision (DESIGN.md §13.2), where
it is called thousands of times a turn. It only needs to be plausible: sampling finds the good move
by comparing outcomes, and is measurably better than the heuristic it is built on.
"""

from __future__ import annotations

from .cards import ALL_CARDS
from .simulator import Table


def play_to_the_bids(table: Table, hand: int) -> int:
    """Take tricks while our side needs them, or while the other side can still be set, and
    otherwise duck, since what is over is only bags. A nil comes before either: our own is kept, a
    partner's covered and an opponent's attacked."""
    legal = table.legal_plays(hand)
    if not legal & (legal - 1):
        return legal.bit_length() - 1
    seat = table.to_act
    bids, taken = table.bids, table.taken
    hidden = ALL_CARDS & ~table.played & ~hand
    if bids[seat] == 0:
        # Once it has failed there is nothing to win either: its tricks only make bags.
        return _duck_lead(table, legal, hidden) if not table.led else _duck(table, legal)

    left, partner, right = (seat + 1) % 4, (seat + 2) % 4, (seat + 3) % 4
    ours = bids[seat] - taken[seat] + (bids[partner] - taken[partner] if bids[partner] else 0)
    theirs = (bids[left] - taken[left] if bids[left] else 0) + (
        bids[right] - taken[right] if bids[right] else 0
    )
    covering = bids[partner] == 0 and not taken[partner]
    target = -1
    if bids[left] == 0 and not taken[left]:
        target = left
    elif bids[right] == 0 and not taken[right]:
        target = right
    # Not if we would then miss our own bid.
    attacking = target >= 0 and ours < table.tricks_left
    wanting = ours > 0 or theirs >= table.tricks_left - 1

    if not table.led:
        if attacking:
            held = legal & ~table.void[target]
            if held:
                return _duck_lead(table, held, hidden)
        if wanting or covering:
            return _strong_lead(table, legal, hand, hidden)
        return _duck_lead(table, legal, hidden)

    best_seat = table.best_seat
    if attacking and not covering:
        under = legal & ~table.winning(legal)
        if best_seat == target and under:
            # The nil is about to take this. Get under it.
            return _highest(table, under)
        if target == left and table.plays_in_trick < 3 and not table.void[left] & table.led:
            # It has still to play. Leave it as little as possible to get under.
            return _lowest(table, legal)
    if covering and (best_seat == partner or table.plays_in_trick < 2):
        over = table.winning(legal)
        if over:
            return _top_of(table, over)
    if wanting:
        return _take(table, legal, hidden, partner)
    return _duck(table, legal)


def _take(table: Table, legal: int, hidden: int, partner: int) -> int:
    over = table.winning(legal)
    if not over:
        return _lowest(table, legal)
    is_last = table.plays_in_trick == 3
    if table.best_seat == partner and (is_last or not table.deck.above[table.best] & hidden):
        return _lowest(table, legal & ~over or legal)
    cheapest = (over & -over).bit_length() - 1
    if is_last or not table.led >> cheapest & 1:
        return cheapest
    top = over.bit_length() - 1
    if not table.deck.above[top] & hidden:
        return top
    if table.plays_in_trick == 1 and legal & ~over:
        # Second to play, without the highest: leave it to partner.
        return _lowest(table, legal)
    if table.best_seat == partner:
        return _lowest(table, legal & ~over or legal)
    return top


def _duck(table: Table, legal: int) -> int:
    """Lose the trick with the most dangerous card that will, or win it with the least use."""
    over = table.winning(legal)
    under = legal & ~over
    if under:
        return _highest(table, under)
    if table.plays_in_trick == 3:
        return _top_of(table, over)
    return (over & -over).bit_length() - 1


def _strong_lead(table: Table, legal: int, hand: int, hidden: int) -> int:
    deck = table.deck
    fallback, shortest = -1, 14
    for suit in deck.suits[:3]:
        held = legal & suit
        if not held:
            continue
        top = held.bit_length() - 1
        if not deck.above[top] & hidden:
            return top
        if held.bit_count() < shortest:
            shortest = held.bit_count()
            fallback = (held & -held).bit_length() - 1
    spades = legal & deck.spades
    if spades:
        top = spades.bit_length() - 1
        others = hidden & deck.spades
        if fallback < 0 or (
            not deck.above[top] & others and spades.bit_count() * 2 > others.bit_count()
        ):
            return top if not deck.above[top] & others else (spades & -spades).bit_length() - 1
    return fallback


def _duck_lead(table: Table, legal: int, hidden: int) -> int:
    """The card with the most above it and the fewest below."""
    deck = table.deck
    choice, safest = -1, -99
    for suit in deck.suits:
        held = legal & suit
        if held:
            low = (held & -held).bit_length() - 1
            above = (deck.above[low] & hidden).bit_count()
            safety = 2 * above - (suit & hidden).bit_count()
            if safety > safest:
                choice, safest = low, safety
    return choice


def _top_of(table: Table, cards: int) -> int:
    """The highest of some cards that would win, short of a spade if there is another way."""
    side = cards & ~table.deck.spades
    if side:
        return side.bit_length() - 1
    if table.led == table.deck.spades:
        return cards.bit_length() - 1
    return (cards & -cards).bit_length() - 1


def _highest(table: Table, cards: int) -> int:
    """The card nearest the top of its suit, a spade before any other."""
    above, spades = table.deck.above, table.deck.spades
    if cards & spades:
        return cards.bit_length() - 1
    choice, fewest = -1, 14
    for suit in table.deck.suits[:3]:
        held = cards & suit
        if held:
            top = held.bit_length() - 1
            over = above[top].bit_count()
            if over < fewest:
                choice, fewest = top, over
    return choice


def _lowest(table: Table, cards: int) -> int:
    """The card nearest the bottom of its suit, a spade only if there is nothing else."""
    above = table.deck.above
    choice, most = -1, -1
    for suit in table.deck.suits[:3]:
        held = cards & suit
        if held:
            low = (held & -held).bit_length() - 1
            over = above[low].bit_count()
            if over > most:
                choice, most = low, over
    return choice if choice >= 0 else (cards & -cards).bit_length() - 1
