from __future__ import annotations

from itertools import pairwise
from random import Random

import pytest

from tricksy.games.errors import IllegalMove, OutOfTurn
from tricksy.games.spades.cards import DECK_NAMES, DECKS, DeckName, parse
from tricksy.games.spades.game import apply_move, legal_moves, new_game
from tricksy.games.spades.house_rules import HouseRules
from tricksy.games.spades.moves import LookAtHand, PlaceBid, PlayCard
from tricksy.games.spades.state import GameState, Phase, Score, Seat, Team

from ._helpers import PLAYERS, bid_all, dealt, random_game, started, with_scores


def play(state: GameState, *names: str) -> GameState:
    for name in names:
        assert state.to_act is not None
        state = apply_move(state, PlayCard(PLAYERS[state.to_act], parse(name)), rng=Random(0))
    return state


@pytest.mark.parametrize("deck", DECK_NAMES)
def test_the_deal(deck: DeckName) -> None:
    state = started(HouseRules(deck=deck))
    assert state.hand is not None
    assert state.hand.dealer is Seat.NORTH and state.to_act is Seat.EAST
    assert [len(state.hand.hands[seat]) for seat in Seat] == [13] * 4
    assert {card for held in state.hand.hands.values() for card in held} == set(DECKS[deck])


def test_the_deal_is_one_shuffle_sliced_in_seat_order() -> None:
    """What replay relies on."""
    deck = list(DECKS["standard"])
    Random(5).shuffle(deck)
    state = started(seed=5)
    assert state.hand is not None
    assert [card for seat in Seat for card in state.hand.hands[seat]] == deck


def test_a_game_needs_four_players() -> None:
    with pytest.raises(ValueError, match="four seats"):
        new_game("g", {Seat.NORTH: "north"}, HouseRules(), rng=Random(0))


@pytest.mark.parametrize(("nil", "least"), [(True, 0), (False, 1)])
def test_a_bid_is_any_number_of_tricks_and_nil_if_allowed(nil: bool, least: int) -> None:
    state = started(HouseRules(nil=nil))
    offered = [m.tricks for m in legal_moves(state, "east") if isinstance(m, PlaceBid)]
    assert offered == list(range(least, 14))
    for tricks in (least - 1, 14):
        with pytest.raises(IllegalMove, match="bid must be"):
            apply_move(state, PlaceBid("east", tricks), rng=Random(0))


def test_everybody_bids_once_and_the_first_to_bid_leads() -> None:
    state = started()
    for seat in (Seat.EAST, Seat.SOUTH, Seat.WEST, Seat.NORTH):
        assert (state.phase, state.to_act) == (Phase.BIDDING, seat)
        assert [legal_moves(state, PLAYERS[other]) for other in Seat if other is not seat] == [
            (),
            (),
            (),
        ]
        state = bid_all(state, 3)
    assert (state.phase, state.to_act) == (Phase.PLAYING, Seat.EAST)


def test_moves_that_are_refused() -> None:
    state = dealt(east="AH KS", south="2H 3D")
    rng = Random(0)
    with pytest.raises(OutOfTurn):
        apply_move(state, PlaceBid("south", 3), rng=rng)
    with pytest.raises(IllegalMove, match="during bidding"):
        apply_move(state, PlayCard("east", parse("AH")), rng=rng)
    with pytest.raises(KeyError):
        apply_move(state, PlaceBid("stranger", 3), rng=rng)
    state = bid_all(state, 3, 3, 3, 3)
    with pytest.raises(IllegalMove, match="while playing"):
        apply_move(state, PlaceBid("east", 3), rng=rng)
    with pytest.raises(IllegalMove, match="does not hold 2H"):
        play(state, "2H")
    with pytest.raises(IllegalMove, match="KS may not be played now"):
        play(state, "KS")
    with pytest.raises(IllegalMove, match="3D may not be played now"):
        play(state, "AH", "3D")


def test_the_winner_of_a_trick_leads_the_next() -> None:
    state = dealt(
        north="5H 6H 7H 8H 9H TH JH QH KH 2D 3D 4D 5D",
        east="AH 2C 3C 4C 5C 6C 7C 8C 9C TC JC QC KC",
        south="2S 3S 4S 5S 6S 7S 8S 9S TS JS QS KS AS",
        west="2H 3H 4H AC 6D 7D 8D 9D TD JD QD KD AD",
    )
    state = play(bid_all(state, 3, 3, 3, 3), "AH", "2S", "2H", "5H")
    assert state.to_act is Seat.SOUTH
    assert state.hand is not None
    assert state.hand.completed_tricks[0].winner is Seat.SOUTH
    assert len(state.hand.hands[Seat.SOUTH]) == 12
    # Broken by the first trick, so South may lead another.
    assert play(state, "3S").to_act is Seat.WEST


@pytest.mark.parametrize(
    ("deck", "card"), [("standard", "2C"), ("jokers", "3C"), ("jokers_and_deuces", "3C")]
)
@pytest.mark.parametrize("holder", ["north", "east", "south", "west"])
def test_the_lowest_club_leads_if_the_rules_say_so(deck: DeckName, card: str, holder: str) -> None:
    config = HouseRules(deck=deck, lowest_club_leads=True)
    state = dealt(config, **{holder: card})
    assert state.to_act is Seat.EAST  # who still bids first
    state = bid_all(state, 3, 3, 3, 3)
    assert state.to_act is Seat[holder.upper()]
    player = PLAYERS[state.to_act]
    assert legal_moves(state, player) == (PlayCard(player, parse(card)),)
    assert state.hand is not None
    other = next(held for held in state.hand.hands[state.to_act] if str(held) != card)
    with pytest.raises(IllegalMove, match=f"only {card}"):
        play(state, str(other))


def test_only_the_first_lead_is_special() -> None:
    """Somebody without a club may trump it, and then leads what they like."""
    state = dealt(
        HouseRules(lowest_club_leads=True),
        north="2C 3H 4H 5H 6H 7H 8H 9H TH JH QH KH AH",
        east="3C 4C 5C 6C 7C 8C 9C TC JC QC KC AC 2H",
        south="2S 3S 4S 5S 6S 7S 8S 9S 2D 3D 4D 5D 6D",
    )
    state = play(bid_all(state, 3, 3, 3, 3), "2C", "AC", "2S", "7D")
    assert state.to_act is Seat.SOUTH
    assert len(legal_moves(state, PLAYERS[Seat.SOUTH])) == 12


@pytest.mark.parametrize(
    ("behind", "score", "may"),
    [(None, 500, False), (100, 99, False), (100, 100, True), (0, 0, True), (0, -10, False)],
)
def test_who_may_bid_blind_nil(behind: int | None, score: int, may: bool) -> None:
    """East is to bid, with no points to the other side's ``score``."""
    config = HouseRules(blind_nil_behind=behind, points_to_win=1000, nil=False)
    state = with_scores(started(config), Score(score), Score(0))
    moves = legal_moves(state, "east")
    assert (moves == (LookAtHand("east"), PlaceBid("east", 0, blind=True))) is may
    if may:
        with pytest.raises(IllegalMove, match="look at your hand before"):
            apply_move(state, PlaceBid("east", 3), rng=Random(0))
        state = apply_move(state, LookAtHand("east"), rng=Random(0))
        assert state.to_act is Seat.EAST
        assert legal_moves(state, "east") == tuple(PlaceBid("east", n) for n in range(1, 14))
    # Having seen it, there is no going back.
    with pytest.raises(IllegalMove, match="may bid blind"):
        apply_move(state, PlaceBid("east", 0, blind=True), rng=Random(0))
    with pytest.raises(IllegalMove, match="seen your hand"):
        apply_move(state, LookAtHand("east"), rng=Random(0))


def test_only_nil_may_be_bid_blind() -> None:
    state = started(HouseRules(blind_nil_behind=0))
    with pytest.raises(IllegalMove, match="from 0 to 0, not 4"):
        apply_move(state, PlaceBid("east", 4, blind=True), rng=Random(0))


def finish_hand(state: GameState) -> GameState:
    """Plays out the hand. With every spade, South takes all thirteen tricks."""
    state = bid_all(state, 1, 10, 1, 1)
    before = state.hand
    assert before is not None
    while state.hand is not None and state.hand.dealer is before.dealer:
        assert state.to_act is not None
        move = legal_moves(state, PLAYERS[state.to_act])[0]
        state = apply_move(state, move, rng=Random(1))
    return state


ALL_THE_SPADES = "2S 3S 4S 5S 6S 7S 8S 9S TS JS QS KS AS"


def test_a_finished_hand_is_scored_and_the_next_dealt_to_the_left() -> None:
    # Thirteen tricks to South: 11 bid, two bags. East and West bid two and took none.
    state = finish_hand(dealt(south=ALL_THE_SPADES))
    assert state.scores == {Team.NORTH_SOUTH: Score(112, 2), Team.EAST_WEST: Score(-20, 0)}
    assert (state.phase, state.to_act) == (Phase.BIDDING, Seat.SOUTH)
    assert state.hand is not None and state.last_hand is not None
    assert state.hand.dealer is Seat.EAST and state.hand.bids == ()
    assert state.last_hand.dealer is Seat.NORTH
    assert len(state.last_hand.tricks) == 13
    assert state.last_hand.results[Team.NORTH_SOUTH].points == 112


def test_the_game_ends_at_the_target_and_not_before() -> None:
    start = dealt(south=ALL_THE_SPADES)
    short = finish_hand(with_scores(start, Score(387), Score(490)))
    assert short.phase is Phase.BIDDING
    done = finish_hand(with_scores(start, Score(388), Score(490)))
    assert (done.phase, done.hand, done.to_act) == (Phase.GAME_OVER, None, None)
    assert done.scores[Team.NORTH_SOUTH] == Score(500, 2)
    assert done.last_hand is not None
    assert all(legal_moves(done, player) == () for player in PLAYERS.values())
    with pytest.raises(IllegalMove, match="over"):
        apply_move(done, PlaceBid("east", 1), rng=Random(0))


def test_a_side_that_falls_to_the_losing_score_ends_the_game() -> None:
    start = dealt(HouseRules(losing_score=-200), south=ALL_THE_SPADES)
    assert finish_hand(with_scores(start, Score(), Score(-179))).phase is Phase.BIDDING
    assert finish_hand(with_scores(start, Score(), Score(-180))).phase is Phase.GAME_OVER


@pytest.mark.parametrize("deck", DECK_NAMES)
@pytest.mark.parametrize("nil", [True, False])
def test_whole_games_keep_every_card_and_add_up(deck: DeckName, nil: bool) -> None:
    config = HouseRules(points_to_win=100, losing_score=-100, deck=deck, nil=nil)
    for seed in range(5):
        states, _ = random_game(config, seed)
        for state in states:
            if state.hand is None:
                continue
            tricks = (*state.hand.completed_tricks, state.hand.current_trick)
            seen = [play.card for trick in tricks for play in trick.plays]
            seen += [card for held in state.hand.hands.values() for card in held]
            assert len(seen) == 52 and set(seen) == set(DECKS[deck])
        for before, after in pairwise(states):
            if after.last_hand is not before.last_hand:
                assert after.last_hand is not None
                for team, result in after.last_hand.results.items():
                    gained = after.scores[team].points - before.scores[team].points
                    assert gained == result.points
