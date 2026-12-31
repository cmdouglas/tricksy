"""The sampler against the engine: over real hands of every contract, the deals it draws must be
exactly the ones that could have produced what a seat has seen, no more and no fewer."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
from dataclasses import replace
from itertools import combinations
from random import Random

import pytest

from tricksy.bots.texas42.knowledge import Knowledge, read_view
from tricksy.bots.texas42.sampler import DealSampler
from tricksy.bots.texas42.tiles import mask_of, tiles_in
from tricksy.games.texas42.contracts import get as get_contract
from tricksy.games.texas42.dominoes import FULL_SET, Domino
from tricksy.games.texas42.errors import IllegalMove
from tricksy.games.texas42.game import apply_move, new_game
from tricksy.games.texas42.house_rules import HouseRules
from tricksy.games.texas42.moves import ConfirmBid, DeclareContract, Pass, PlaceBid
from tricksy.games.texas42.projection import project
from tricksy.games.texas42.state import Bid, GameState, PendingBid, Seat, Trick

from ...games.texas42._helpers import PLAYERS, player_of
from ._helpers import CONTRACTS, config_for, random_hand

#: Plunge and splash need three doubles here, so bidding one says something about the hand.
CONFIG = config_for(allow_declared_lead="always", minimum_doubles=3)


def _hands(state: GameState) -> list[int]:
    assert state.hand is not None
    return [mask_of(state.hand.hands[seat]) for seat in Seat]


def _knowledge(state: GameState, seat: Seat) -> Knowledge:
    return read_view(project(state, player_of(seat)), state.config)[1]


def _could_have_happened(state: GameState, hands: list[int]) -> bool:
    """Whether the hand so far would have been legal had the unplayed tiles been ``hands``. Asks the
    engine's contracts directly, sharing nothing with how the bot reasons about it."""
    hand = state.hand
    assert hand is not None
    tricks = (*hand.completed_tricks, hand.current_trick)
    held: dict[Seat, set[Domino]] = {
        seat: {FULL_SET[tile] for tile in tiles_in(hands[seat])} for seat in Seat
    }
    for trick in tricks:
        for play in trick.plays:
            held[play.seat].add(play.domino)
    if any(len(tiles) != 7 for tiles in held.values()):
        return False

    named = [bid for bid in hand.bids if bid.contract is not None]
    if hand.contract is not None and hand.declarer is not None:
        # Naming it after the auction shows as much as naming it in the bid.
        named.append(Bid(hand.declarer, contract=hand.contract, marks=7))
    for bid in named:
        if bid.contract is not None:
            try:
                get_contract(bid.contract).validate_bid(bid, tuple(held[bid.bidder]), state.config)
            except IllegalMove:
                return False
    if hand.contract is None:
        return True
    contract = get_contract(hand.contract)
    for trick in tricks:
        for position, play in enumerate(trick.plays):
            so_far = Trick(plays=trick.plays[:position], declared_suit=trick.declared_suit)
            legal = contract.legal_plays(tuple(held[play.seat]), so_far, hand.trump, state.config)
            if play.domino not in legal:
                return False
            held[play.seat].remove(play.domino)
    return True


@pytest.mark.parametrize("contract", CONTRACTS)
def test_every_sampled_deal_could_really_have_happened(contract: str) -> None:
    rng = Random(f"{contract}-sound")
    for _ in range(4):
        for state in random_hand(contract, CONFIG, rng):
            seat = rng.choice(list(Seat))
            sampler = DealSampler(_knowledge(state, seat))
            for _ in range(10):
                deal = sampler.sample(rng)
                assert deal[seat] == _hands(state)[seat]
                assert _could_have_happened(state, deal)


def _all_deals(knowledge: Knowledge) -> Iterator[list[int]]:
    """Every way to share out the unseen tiles by hand size alone."""
    first, second, third = (seat for seat in Seat if seat != knowledge.seat)
    unseen = set(tiles_in(knowledge.unseen))
    for a in combinations(sorted(unseen), knowledge.sizes[first]):
        for b in combinations(sorted(unseen - set(a)), knowledge.sizes[second]):
            deal = [0] * len(Seat)
            deal[knowledge.seat] = knowledge.hand
            deal[first] = sum(1 << tile for tile in a)
            deal[second] = sum(1 << tile for tile in b)
            deal[third] = knowledge.unseen & ~deal[first] & ~deal[second]
            yield deal


@pytest.mark.parametrize("contract", CONTRACTS)
def test_no_possible_deal_is_left_out(contract: str) -> None:
    """Late in a hand there are few enough deals to try them all. The sampler's count must be
    exactly those the engine would have allowed, the real one among them."""
    rng = Random(f"{contract}-complete")
    checked = 0
    # Most hands that must win or lose every trick are over long before that.
    while checked < 20:
        for state in random_hand(contract, CONFIG, rng):
            assert state.hand is not None and state.to_act is not None
            if len(state.hand.completed_tricks) < 5:
                continue
            knowledge = _knowledge(state, state.to_act)
            possible = [d for d in _all_deals(knowledge) if _could_have_happened(state, d)]
            assert _hands(state) in possible
            assert DealSampler(knowledge).count == len(possible)
            checked += 1


def test_every_consistent_deal_is_equally_likely() -> None:
    """A tile-at-a-time dealer passes every other test here and fails this one: with voids known,
    it favours some deals over others."""
    rng = Random(11)
    for _ in range(200):
        for state in random_hand("standard", CONFIG, rng):
            assert state.hand is not None and state.to_act is not None
            if len(state.hand.completed_tricks) != 4:
                continue
            knowledge = _knowledge(state, state.to_act)
            sampler = DealSampler(knowledge)
            if any(knowledge.ruled_out) and 20 <= sampler.count <= 60:
                draws = 400 * sampler.count
                seen = Counter(tuple(sampler.sample(rng)) for _ in range(draws))
                assert len(seen) == sampler.count
                # Counts vary by about 20 around 400, so this is six standard deviations.
                assert all(280 < n < 520 for n in seen.values())
                return
    raise AssertionError("no position with the right number of deals turned up")


def test_a_declined_plunge_still_shows_the_doubles() -> None:
    config = HouseRules(contract_options={"plunge": {"minimum_doubles": 1}})
    state = new_game("g-declined", PLAYERS, config, rng=Random(12))
    propose = PlaceBid(actor=player_of(Seat.EAST), contract="plunge", points=None, marks=4)
    state = apply_move(state, propose, rng=Random(0))
    state = apply_move(state, ConfirmBid(actor=player_of(Seat.WEST), accept=False), rng=Random(0))
    assert _knowledge(state, Seat.NORTH).min_doubles == (0, 1, 0, 0)


def _doubles_game(seed: int) -> GameState:
    """East to bid, holding the four doubles that plunge and splash ask for here."""
    rng = Random(seed)
    config = HouseRules(
        enabled_contracts=frozenset(CONTRACTS),
        contract_options={
            name: {"minimum_doubles": 4, "minimum_marks": 1} for name in ("plunge", "splash")
        },
    )
    while True:
        state = new_game("g-doubles", PLAYERS, config, rng=rng)
        assert state.hand is not None
        if sum(d.is_double for d in state.hand.hands[Seat.EAST]) >= 4:
            return state


def test_a_plunge_shows_its_doubles_even_when_it_is_outbid() -> None:
    rng = Random(12)
    state = _doubles_game(12)
    bid = PlaceBid(actor=player_of(Seat.EAST), contract="plunge", points=None, marks=1)
    state = apply_move(state, bid, rng=rng)
    assert state.hand is not None and isinstance(state.hand.pending_bid, PendingBid)
    assert _knowledge(state, Seat.WEST).min_doubles[Seat.EAST] == 4
    state = apply_move(state, ConfirmBid(actor=player_of(Seat.WEST), accept=True), rng=rng)
    state = apply_move(state, PlaceBid(actor=player_of(Seat.SOUTH), marks=2), rng=rng)

    knowledge = _knowledge(state, Seat.WEST)
    assert knowledge.min_doubles == (0, 4, 0, 0)
    sampler = DealSampler(knowledge)
    for _ in range(50):
        east = sampler.sample(rng)[Seat.EAST]
        assert sum(FULL_SET[tile].is_double for tile in tiles_in(east)) >= 4


def test_a_splash_shows_its_doubles_only_once_it_is_named() -> None:
    rng = Random(12)
    state = _doubles_game(12)
    state = apply_move(state, PlaceBid(actor=player_of(Seat.EAST), marks=1), rng=rng)
    for seat in (Seat.SOUTH, Seat.WEST, Seat.NORTH):
        assert _knowledge(state, Seat.WEST).min_doubles == (0, 0, 0, 0)
        state = apply_move(state, Pass(actor=player_of(seat)), rng=rng)
    splash = DeclareContract(actor=player_of(Seat.EAST), contract="splash")
    state = apply_move(state, splash, rng=rng)
    assert _knowledge(state, Seat.WEST).min_doubles == (0, 4, 0, 0)


def test_contradictory_knowledge_raises_rather_than_guessing() -> None:
    state = new_game("g-impossible", PLAYERS, CONFIG, rng=Random(13))
    knowledge = _knowledge(state, Seat.NORTH)
    ruled_out = list(knowledge.ruled_out)
    ruled_out[Seat.EAST] = knowledge.unseen
    with pytest.raises(ValueError, match="no deal is consistent"):
        DealSampler(replace(knowledge, ruled_out=tuple(ruled_out)))


@pytest.mark.parametrize("contract", CONTRACTS)
def test_the_table_read_from_a_view_matches_the_game(contract: str) -> None:
    rng = Random(f"{contract}-table")
    for state in random_hand(contract, CONFIG, rng):
        assert state.hand is not None and state.to_act is not None
        view = project(state, player_of(state.to_act))
        table, _ = read_view(view, state.config)
        assert table is not None
        assert table.to_act == state.to_act
        assert sum(table.tricks) == len(state.hand.completed_tricks)
        assert table.plays_in_trick == len(state.hand.current_trick.plays)
        own = _hands(state)[state.to_act]
        assert len(table.legal_plays(own)) == len(view["legal_moves"])


def test_there_is_nothing_to_know_between_hands() -> None:
    with pytest.raises(ValueError, match="no hand in progress"):
        read_view({"hand": None}, CONFIG)
