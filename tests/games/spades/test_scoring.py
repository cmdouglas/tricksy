from __future__ import annotations

import pytest

from tricksy.games.spades.house_rules import HouseRules
from tricksy.games.spades.scoring import add_result, is_over, score_hand
from tricksy.games.spades.state import Bid, HandResult, Score, Seat, Team

from ._helpers import taken_by

N, E, S, W = Seat


def result_for_north_south(
    bids: tuple[int, int],
    taken: tuple[int, int],
    *,
    bags: int = 0,
    config: HouseRules | None = None,
) -> tuple[HandResult, Score]:
    """What North and South's bids and tricks came to, and their score after it."""
    config = config or HouseRules()
    before = {Team.NORTH_SOUTH: Score(0, bags), Team.EAST_WEST: Score()}
    results = score_hand(
        [Bid(E, 1), Bid(S, bids[1]), Bid(W, 1), Bid(N, bids[0])],
        taken_by({N: taken[0], S: taken[1], E: 13 - sum(taken), W: 0}),
        before,
        config,
    )
    result = results[Team.NORTH_SOUTH]
    return result, add_result(before[Team.NORTH_SOUTH], result, config)


@pytest.mark.parametrize(
    ("bids", "taken", "bid_points", "nil_points", "bags"),
    [
        ((4, 3), (4, 3), 70, 0, 0),
        # Only the total counts.
        ((4, 3), (0, 7), 70, 0, 0),
        ((4, 3), (6, 3), 70, 0, 2),
        ((4, 3), (3, 3), -70, 0, 0),
        ((4, 3), (0, 0), -70, 0, 0),
        ((13, 0), (13, 0), 130, 100, 0),
        ((0, 5), (0, 5), 50, 100, 0),
        ((0, 5), (0, 7), 50, 100, 2),
        ((0, 5), (0, 4), -50, 100, 0),
        # A failed nil's tricks are bags, and do not help the partner.
        ((0, 5), (2, 5), 50, -100, 2),
        ((0, 5), (2, 6), 50, -100, 3),
        ((0, 5), (2, 4), -50, -100, 2),
        # Each of two nils stands on its own.
        ((0, 0), (0, 0), 0, 200, 0),
        ((0, 0), (0, 3), 0, 0, 3),
        ((0, 0), (1, 3), 0, -200, 4),
    ],
)
def test_what_a_hand_is_worth(
    bids: tuple[int, int], taken: tuple[int, int], bid_points: int, nil_points: int, bags: int
) -> None:
    result, score = result_for_north_south(bids, taken)
    assert result == HandResult(bid_points, nil_points, bags, penalty=0)
    assert score == Score(bid_points + nil_points + bags, bags)


@pytest.mark.parametrize(
    ("before", "over", "penalty", "after"),
    [(8, 1, 0, 9), (8, 2, -100, 0), (8, 4, -100, 2), (0, 12, -100, 2), (9, 11, -200, 0)],
)
def test_reaching_ten_bags_costs_a_hundred_and_the_count_carries_on(
    before: int, over: int, penalty: int, after: int
) -> None:
    result, score = result_for_north_south((1, 0), (1 + over, 0), bags=before)
    assert (result.bags, result.penalty) == (over, penalty)
    assert score == Score(10 + 100 + over + penalty, after)


def test_the_bag_rules_are_the_games_own() -> None:
    strict = HouseRules(bags_per_penalty=5, bag_penalty=50)
    assert result_for_north_south((2, 2), (4, 2), bags=4, config=strict)[1] == Score(-8, 1)
    free = HouseRules(bag_penalty=0)
    assert result_for_north_south((2, 2), (4, 2), bags=9, config=free)[1].points == 42


def test_each_side_is_scored_on_its_own() -> None:
    results = score_hand(
        [Bid(E, 5), Bid(S, 3), Bid(W, 0), Bid(N, 4)],
        taken_by({N: 6, E: 4, S: 2, W: 1}),
        dict.fromkeys(Team, Score()),
        HouseRules(),
    )
    assert results == {
        Team.NORTH_SOUTH: HandResult(70, 0, 1, 0),
        Team.EAST_WEST: HandResult(-50, -100, 1, 0),
    }


@pytest.mark.parametrize(
    ("losing_score", "north_south", "east_west", "over"),
    [
        (None, 499, 0, False),
        (None, 500, 0, True),
        (None, 510, 505, True),
        (None, 505, 505, False),
        (None, -900, 0, False),
        (-200, -199, 0, False),
        (-200, -200, 0, True),
        (-200, 0, -350, True),
        (-200, -210, -210, False),
    ],
)
def test_when_the_game_is_over(
    losing_score: int | None, north_south: int, east_west: int, over: bool
) -> None:
    scores = {Team.NORTH_SOUTH: Score(north_south), Team.EAST_WEST: Score(east_west)}
    assert is_over(scores, HouseRules(losing_score=losing_score)) is over


@pytest.mark.parametrize(("taken", "nil_points"), [(0, 200), (1, -200)])
def test_a_blind_nil_is_worth_twice_as_much(taken: int, nil_points: int) -> None:
    bids = [Bid(E, 0), Bid(S, 0, blind=True), Bid(W, 3), Bid(N, 5)]
    before = dict.fromkeys(Team, Score())
    tricks = taken_by({N: 5, S: taken, W: 8 - taken, E: 0})
    results = score_hand(bids, tricks, before, HouseRules())
    assert results[Team.NORTH_SOUTH].nil_points == nil_points
    assert results[Team.EAST_WEST].nil_points == 100
