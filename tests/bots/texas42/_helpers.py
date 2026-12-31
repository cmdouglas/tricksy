"""Real hands of any contract under any house rules, for holding the simulator and the sampler to
the engine."""

from __future__ import annotations

from collections.abc import Iterator
from itertools import product
from random import Random

from tricksy.games.texas42.contracts import available
from tricksy.games.texas42.contracts import get as get_contract
from tricksy.games.texas42.game import apply_move, legal_moves, new_game
from tricksy.games.texas42.house_rules import AllowDeclaredLead, HouseRules
from tricksy.games.texas42.moves import ConfirmBid, DeclareContract, Move, Pass, PlaceBid
from tricksy.games.texas42.state import GameState, Phase

from ...games.texas42._helpers import PLAYERS, player_of

CONTRACTS = available()

_DECLARED_LEADS: tuple[AllowDeclaredLead, ...] = ("never", "first_trick", "always")


def config_for(
    *,
    doubles_are_own_suit: bool = False,
    allow_declared_lead: AllowDeclaredLead = "never",
    minimum_doubles: int = 0,
) -> HouseRules:
    """Every contract enabled and, by default, biddable on any hand."""
    entry = {"minimum_doubles": minimum_doubles, "minimum_marks": 1}
    return HouseRules(
        enabled_contracts=frozenset(CONTRACTS),
        contract_options={"plunge": entry, "splash": entry},
        doubles_are_own_suit=doubles_are_own_suit,
        allow_declared_lead=allow_declared_lead,
        marks_to_win=1000,
    )


#: Every combination of the house rules that change how tiles play.
CONFIGS = {
    f"{'doubles-suit' if own else 'doubles-high'}-{leads}": config_for(
        doubles_are_own_suit=own, allow_declared_lead=leads
    )
    for own, leads in product((False, True), _DECLARED_LEADS)
}


def hand_ready_to_play(contract: str, config: HouseRules, rng: Random) -> GameState | None:
    """A freshly dealt hand taken through a real auction to its first lead: some seats pass, one
    bids ``contract``, the rest pass. ``None`` if the bidder's hand does not qualify."""
    state = new_game("g-bots", PLAYERS, config, rng=rng)
    passes_first = rng.randrange(4)
    turns = 0
    while state.phase is not Phase.PLAYING:
        assert state.to_act is not None
        options = legal_moves(state, player_of(state.to_act))
        choice: list[Move]
        if state.phase is Phase.DECLARING:
            choice = [
                m for m in options if isinstance(m, DeclareContract) and m.contract == contract
            ]
        elif isinstance(options[0], ConfirmBid):
            choice = [m for m in options if isinstance(m, ConfirmBid) and m.accept]
        elif turns == passes_first:
            named = contract if get_contract(contract).requires_partner_confirmation() else None
            choice = [
                m
                for m in options
                if isinstance(m, PlaceBid)
                and m.contract == named
                and (contract == "standard" or m.marks is not None)
            ]
        else:
            choice = [m for m in options if isinstance(m, Pass)]
        if not choice:
            return None
        state = apply_move(state, rng.choice(choice), rng=rng)
        turns += 1
    return state


def random_hand(contract: str, config: HouseRules, rng: Random) -> Iterator[GameState]:
    """Every state of one hand of ``contract`` at which somebody has a tile to play."""
    state = None
    while state is None:
        state = hand_ready_to_play(contract, config, rng)
    for _ in range(28):
        yield state
        assert state.to_act is not None
        move = rng.choice(legal_moves(state, player_of(state.to_act)))
        state = apply_move(state, move, rng=rng)
        if state.phase is not Phase.PLAYING:
            return
