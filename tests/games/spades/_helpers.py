"""Scaffolding for scripted hands and whole random games."""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import replace
from random import Random

from tricksy.games.ids import PlayerId
from tricksy.games.spades.cards import DECKS, Card, parse
from tricksy.games.spades.events import Event, events_for_move, hand_dealt_event
from tricksy.games.spades.game import apply_move, legal_moves, new_game
from tricksy.games.spades.house_rules import HouseRules
from tricksy.games.spades.moves import Move, PlaceBid
from tricksy.games.spades.state import GameState, Phase, Score, Seat, Team, Trick

PLAYERS: dict[Seat, PlayerId] = {seat: seat.name.lower() for seat in Seat}


def cards(text: str) -> tuple[Card, ...]:
    return tuple(parse(name) for name in text.split())


def started(config: HouseRules | None = None, *, seed: int = 0) -> GameState:
    return new_game("g", PLAYERS, config or HouseRules(), rng=Random(seed))


def dealt(config: HouseRules | None = None, **pinned: str) -> GameState:
    """A new game where some seats hold the cards given, filled up to thirteen from the rest."""
    state = started(config)
    fixed = {Seat[name.upper()]: cards(text) for name, text in pinned.items()}
    used = {card for held in fixed.values() for card in held}
    rest = [card for card in DECKS[state.config.deck] if card not in used]
    hands = {}
    for seat in Seat:
        held = fixed.get(seat, ())
        missing = 13 - len(held)
        hands[seat] = (*held, *rest[:missing])
        rest = rest[missing:]
    assert state.hand is not None
    return replace(state, hand=replace(state.hand, hands=hands))


def bid_all(state: GameState, *tricks: int) -> GameState:
    """The four bids in the order they are made, from the dealer's left."""
    for number in tricks:
        assert state.to_act is not None
        state = apply_move(state, PlaceBid(PLAYERS[state.to_act], number), rng=Random(0))
    return state


def with_scores(state: GameState, north_south: Score, east_west: Score) -> GameState:
    return replace(state, scores={Team.NORTH_SOUTH: north_south, Team.EAST_WEST: east_west})


def taken_by(counts: Mapping[Seat, int]) -> tuple[Trick, ...]:
    assert sum(counts.values()) == 13
    return tuple(Trick(winner=seat) for seat, count in counts.items() for _ in range(count))


def sensible(state: GameState, options: Sequence[Move], rng: Random) -> Move:
    """Any card, but a bid near what a hand takes, so that scores climb and games end."""
    if state.phase is Phase.BIDDING:
        near = [move for move in options if isinstance(move, PlaceBid) and move.tricks <= 3]
        return rng.choice(near)
    return rng.choice(options)


def random_game(config: HouseRules, seed: int) -> tuple[list[GameState], list[Event]]:
    """Every state of a whole game, and its log."""
    rng = Random(seed)
    state = new_game("g", PLAYERS, config, rng=rng)
    assert state.hand is not None
    states, log = [state], list[Event]([hand_dealt_event(state.hand)])
    while state.phase is not Phase.GAME_OVER:
        assert state.to_act is not None and len(states) < 20_000
        move = sensible(state, legal_moves(state, PLAYERS[state.to_act]), rng)
        after = apply_move(state, move, rng=rng)
        log.extend(events_for_move(state, move, after))
        states.append(after)
        state = after
    return states, log


def strings_in(value: object) -> Iterator[str]:
    if isinstance(value, dict):
        for item in value.values():
            yield from strings_in(item)
    elif isinstance(value, list):
        for item in value:
            yield from strings_in(item)
    elif isinstance(value, str):
        yield value
