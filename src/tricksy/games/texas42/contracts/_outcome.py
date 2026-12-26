"""Whether a hand's result is settled yet, shared by the contracts that count it the same way.

Each function says whether the declaring side has made its contract: ``True``, ``False``, or
``None`` while the tricks still to come could decide it either way.
"""

from __future__ import annotations

from ..scoring import TRICKS_PER_HAND, needed_to_set
from ..state import Bid, HandState, Team, other_team, team_of


def winning_bid(hand: HandState) -> Bid:
    return next(b for b in hand.bids if b.bidder == hand.declarer and not b.is_pass)


def took_points(hand: HandState, needed: int) -> bool | None:
    """For a contract made by taking at least ``needed`` of the hand's 42 points."""
    taken = {team: 0 for team in Team}
    for trick in hand.completed_tricks:
        assert trick.winner is not None
        taken[team_of(trick.winner)] += trick.points
    declaring = _declaring_team(hand)
    if taken[declaring] >= needed:
        return True
    if taken[other_team(declaring)] >= needed_to_set(needed):
        return False
    return None


def won_every_trick(hand: HandState) -> bool | None:
    declaring = _declaring_team(hand)
    return _unless_broken(hand, all(team == declaring for team in _trick_winners(hand)))


def lost_every_trick(hand: HandState) -> bool | None:
    declaring = _declaring_team(hand)
    return _unless_broken(hand, all(team != declaring for team in _trick_winners(hand)))


def marks_for(hand: HandState, made: bool | None, stake: int) -> dict[Team, int] | None:
    """``stake`` marks to whichever side ``made`` says won them, if that is settled."""
    if made is None:
        return None
    declaring = _declaring_team(hand)
    return {declaring if made else other_team(declaring): stake}


def _unless_broken(hand: HandState, unbroken: bool) -> bool | None:
    """One wrong trick settles an all-or-nothing contract; making it takes the whole hand."""
    if not unbroken:
        return False
    return True if len(hand.completed_tricks) == TRICKS_PER_HAND else None


def _declaring_team(hand: HandState) -> Team:
    assert hand.declarer is not None
    return team_of(hand.declarer)


def _trick_winners(hand: HandState) -> list[Team]:
    return [team_of(trick.winner) for trick in hand.completed_tricks if trick.winner is not None]
