"""Engine entry points: state and proposed move in, new state or error out."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from random import Random
from typing import Any

from tricksy.games.engine import Standing
from tricksy.games.errors import IllegalMove, OutOfTurn
from tricksy.games.ids import GameId, PlayerId

from .cards import DECKS, Card, lowest_club
from .house_rules import HouseRules
from .moves import LookAtHand, Move, PlaceBid, PlayCard
from .scoring import add_result, is_over, score_hand
from .state import (
    TRICKS_PER_HAND,
    Bid,
    FinishedHand,
    GameState,
    HandState,
    Phase,
    PlayedCard,
    Seat,
    Team,
    Trick,
    next_seat,
    seat_of,
    team_of,
)
from .tricks import legal_plays, spades_broken, trick_winner


def new_game(
    game_id: GameId, players: Mapping[Any, PlayerId], config: HouseRules, *, rng: Random
) -> GameState:
    """Create a game and deal the first hand, with North dealing."""
    if set(players) != set(Seat):
        raise ValueError(f"a game needs all four seats filled, got {sorted(players)}")
    dealer = Seat.NORTH
    return GameState(
        game_id=game_id,
        config=config,
        players={Seat(seat): player_id for seat, player_id in players.items()},
        hand=_deal_hand(config, dealer, rng),
        to_act=next_seat(dealer),
    )


def apply_move(state: GameState, move: Move, *, rng: Random) -> GameState:
    """The state after ``move``, with the next hand dealt if it ended one.

    ``rng`` is used only for that deal, but always required, so that one call always leaves the game
    waiting for somebody or over. Raises :class:`~tricksy.games.errors.RulesError` on any rejection,
    and ``KeyError`` for a player who is not in the game.
    """
    if state.phase is Phase.GAME_OVER:
        raise IllegalMove("the game is over")
    seat = seat_of(state, move.actor)
    if seat is not state.to_act:
        raise OutOfTurn(f"{move.actor} is not the seat to act")
    if state.phase is Phase.BIDDING:
        if isinstance(move, LookAtHand):
            return _look(state, seat)
        if not isinstance(move, PlaceBid):
            raise IllegalMove(f"{move.kind} is not legal during bidding")
        return _bid(state, seat, move)
    if not isinstance(move, PlayCard):
        raise IllegalMove(f"{move.kind} is not legal while playing")
    return _play(state, seat, move, rng)


def legal_moves(state: GameState, player_id: PlayerId) -> tuple[Move, ...]:
    """Every move ``player_id`` may make right now; empty when it is not their turn."""
    if state.to_act is None or state.players[state.to_act] != player_id:
        return ()
    if is_hand_hidden(state, state.to_act):
        return LookAtHand(player_id), PlaceBid(player_id, 0, blind=True)
    if state.phase is Phase.BIDDING:
        return tuple(PlaceBid(player_id, tricks) for tricks in _legal_bids(state.config))
    return tuple(PlayCard(player_id, card) for card in _playable(state, state.to_act))


def standing(state: GameState) -> Standing:
    """What storage writes beside the state, for whoever may not see it."""
    return Standing(
        players=state.players,
        to_act=state.to_act,
        is_over=state.phase is Phase.GAME_OVER,
        scores={team.name.lower(): score.points for team, score in state.scores.items()},
    )


def is_hand_hidden(state: GameState, seat: Seat) -> bool:
    """Whether ``seat`` may not see its own hand yet, because it can still bid blind nil. Its turn
    comes to bid so or to look."""
    behind, hand = state.config.blind_nil_behind, state.hand
    if behind is None or hand is None or state.phase is not Phase.BIDDING:
        return False
    if any(bid.bidder is seat for bid in hand.bids) or (hand.has_looked and seat is state.to_act):
        return False
    ours = team_of(seat)
    return state.scores[Team(1 - ours)].points - state.scores[ours].points >= behind


def _look(state: GameState, seat: Seat) -> GameState:
    if not is_hand_hidden(state, seat):
        raise IllegalMove("you have seen your hand already")
    assert state.hand is not None
    return replace(state, hand=replace(state.hand, has_looked=True))


def _legal_bids(config: HouseRules) -> range:
    return range(0 if config.nil else 1, TRICKS_PER_HAND + 1)


def _playable(state: GameState, seat: Seat) -> tuple[Card, ...]:
    hand = state.hand
    assert hand is not None
    deck = state.config.deck
    if state.config.lowest_club_leads and not (hand.completed_tricks or hand.current_trick.plays):
        return (lowest_club(deck),)
    broken = spades_broken(hand, deck)
    return legal_plays(hand.hands[seat], hand.current_trick, deck, broken=broken)


def _bid(state: GameState, seat: Seat, move: PlaceBid) -> GameState:
    hand = state.hand
    assert hand is not None
    if is_hand_hidden(state, seat):
        if not move.blind:
            raise IllegalMove("look at your hand before you bid on it, or bid blind nil")
    elif move.blind:
        raise IllegalMove("only somebody who could not see their hand may bid blind")
    allowed = range(1) if move.blind else _legal_bids(state.config)
    if move.tricks not in allowed:
        raise IllegalMove(f"a bid must be from {allowed[0]} to {allowed[-1]}, not {move.tricks}")
    bids = (*hand.bids, Bid(seat, move.tricks, move.blind))
    is_last = len(bids) == len(Seat)
    # The last to bid is the dealer, so the next seat is also the one who usually leads.
    to_act = next_seat(seat)
    if is_last and state.config.lowest_club_leads:
        opening = lowest_club(state.config.deck)
        to_act = next(holder for holder, held in hand.hands.items() if opening in held)
    return replace(
        state,
        phase=Phase.PLAYING if is_last else Phase.BIDDING,
        hand=replace(hand, bids=bids, has_looked=False),
        to_act=to_act,
    )


def _play(state: GameState, seat: Seat, move: PlayCard, rng: Random) -> GameState:
    hand = state.hand
    assert hand is not None
    held = hand.hands[seat]
    if move.card not in held:
        raise IllegalMove(f"{move.actor} does not hold {move.card}")
    playable = _playable(state, seat)
    if move.card not in playable:
        allowed = ", ".join(map(str, playable))
        raise IllegalMove(f"{move.card} may not be played now, only {allowed}")

    trick = Trick((*hand.current_trick.plays, PlayedCard(seat, move.card)))
    hand = replace(
        hand,
        hands={**hand.hands, seat: tuple(card for card in held if card != move.card)},
        current_trick=trick,
    )
    if len(trick.plays) < len(Seat):
        return replace(state, hand=hand, to_act=next_seat(seat))

    winner = trick_winner(trick, state.config.deck)
    hand = replace(
        hand,
        completed_tricks=(*hand.completed_tricks, replace(trick, winner=winner)),
        current_trick=Trick(),
    )
    # Every trick is played, even once both bids are settled, because bags count to the end.
    if len(hand.completed_tricks) < TRICKS_PER_HAND:
        return replace(state, hand=hand, to_act=winner)
    return _complete_hand(state, hand, rng)


def _complete_hand(state: GameState, hand: HandState, rng: Random) -> GameState:
    results = score_hand(hand.bids, hand.completed_tricks, state.scores, state.config)
    scores = {
        team: add_result(score, results[team], state.config) for team, score in state.scores.items()
    }
    state = replace(
        state,
        scores=scores,
        last_hand=FinishedHand(hand.dealer, hand.bids, hand.completed_tricks, results),
    )
    if is_over(scores, state.config):
        return replace(state, phase=Phase.GAME_OVER, hand=None, to_act=None)
    dealer = next_seat(hand.dealer)
    return replace(
        state,
        phase=Phase.BIDDING,
        hand=_deal_hand(state.config, dealer, rng),
        to_act=next_seat(dealer),
    )


def _deal_hand(config: HouseRules, dealer: Seat, rng: Random) -> HandState:
    """One shuffle, then thirteen cards per seat in ``Seat`` order.

    **Replay depends on exactly that.** It rebuilds a game by handing each recorded deal back
    through ``rng.shuffle``, so a second shuffle or another order would not raise anywhere: it would
    quietly rebuild a different game (DESIGN.md §11.1).
    """
    cards = list(DECKS[config.deck])
    rng.shuffle(cards)
    size = TRICKS_PER_HAND
    return HandState(
        dealer=dealer, hands={seat: tuple(cards[seat * size : (seat + 1) * size]) for seat in Seat}
    )
