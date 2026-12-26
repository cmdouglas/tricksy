"""Bidding state machine (DESIGN.md §5).

Turn order is a single pass around the table starting at the dealer's left: each seat bids or
passes exactly once, except the dealer may not pass if the other three already have (see
``legal_bids``) - so the auction always ends with at least one real bid, never four passes.

Bids strictly increase: any mark bid outranks any point bid, and within a tier the higher
points/marks wins (see ``_rank``). Everybody hears a bid, so a mark bid does not say what it is for:
whoever wins the auction names the contract then (see ``legal_declarations``). The exception is a
contract requiring partner confirmation (plunge), which has to be named to be asked about. It does
not enter ``hand.bids`` until the partner accepts; declined, it goes to
``hand.declined_bids`` instead and the proposer acts again on the same turn. Both the proposal and
the refusal are public.
"""

from __future__ import annotations

from dataclasses import replace

from .contracts import get_enabled as get_enabled_contract
from .errors import IllegalMove, OutOfTurn
from .house_rules import STANDARD_CONTRACT, HouseRules
from .moves import ConfirmBid, DeclareContract, Pass, PlaceBid
from .scoring import MAX_HAND_POINTS, MINIMUM_BID
from .state import Bid, GameState, PendingBid, Phase, Seat, partner_of, seat_of
from .suits import NUMBER_SUITS, Suit, Trump

_MAX_MARKS = 7


def legal_bids(state: GameState) -> tuple[Bid, ...]:
    """Every bid the player to act may legally make, for client display and validation."""
    hand = state.hand
    assert hand is not None and state.to_act is not None
    actor = state.to_act
    high = _highest_rank(hand.bids)

    options: list[Bid] = []
    for points in range(MINIMUM_BID, MAX_HAND_POINTS + 1):
        candidate = Bid(bidder=actor, points=points)
        if _rank(candidate) > high:
            options.append(candidate)

    for marks in range(1, _MAX_MARKS + 1):
        candidate = Bid(bidder=actor, marks=marks)
        if _rank(candidate) > high:
            options.append(candidate)

    for name in sorted(state.config.enabled_contracts):
        contract = get_enabled_contract(name, state.config)
        if not contract.requires_partner_confirmation():
            continue
        for marks in range(1, _MAX_MARKS + 1):
            candidate = Bid(bidder=actor, contract=name, marks=marks)
            if _rank(candidate) <= high:
                continue
            try:
                contract.validate_bid(candidate, hand.hands[actor], state.config)
            except IllegalMove:
                continue
            options.append(candidate)

    if not _dealer_must_bid(state):
        options.append(Bid(bidder=actor))
    return tuple(options)


def apply_bid(state: GameState, move: PlaceBid | Pass) -> GameState:
    """Validate and apply a bid or pass, advancing the auction.

    Raises :class:`~tricksy.games.texas42.errors.OutOfTurn` or
    :class:`~tricksy.games.texas42.errors.IllegalMove`.
    """
    hand = state.hand
    assert hand is not None and state.to_act is not None
    actor_seat = seat_of(state, move.actor)
    if actor_seat != state.to_act:
        raise OutOfTurn(f"{move.actor} is not the seat to act")

    candidate = (
        Bid(bidder=actor_seat)
        if isinstance(move, Pass)
        else Bid(bidder=actor_seat, contract=move.contract, points=move.points, marks=move.marks)
    )
    if candidate not in legal_bids(state):
        raise IllegalMove(f"{candidate} is not a legal bid")

    if candidate.contract is not None:
        assert candidate.marks is not None
        pending = PendingBid(bidder=actor_seat, contract=candidate.contract, marks=candidate.marks)
        new_hand = replace(hand, pending_bid=pending)
        return replace(state, hand=new_hand, to_act=partner_of(actor_seat))

    new_hand = replace(hand, bids=(*hand.bids, candidate))
    new_state = replace(state, hand=new_hand)
    return _settle_or_advance(new_state, actor_seat)


def apply_confirmation(state: GameState, move: ConfirmBid) -> GameState:
    """Apply the partner's public accept/decline of a pending plunge proposal."""
    hand = state.hand
    assert hand is not None and hand.pending_bid is not None
    pending = hand.pending_bid
    if seat_of(state, move.actor) != state.to_act:
        raise OutOfTurn(f"{move.actor} is not the seat awaiting confirmation")

    if not move.accept:
        new_hand = replace(hand, pending_bid=None, declined_bids=(*hand.declined_bids, pending))
        return replace(state, hand=new_hand, to_act=pending.bidder)

    confirmed = Bid(bidder=pending.bidder, contract=pending.contract, marks=pending.marks)
    new_hand = replace(hand, bids=(*hand.bids, confirmed), pending_bid=None)
    new_state = replace(state, hand=new_hand)
    return _settle_or_advance(new_state, pending.bidder)


def auction_is_settled(state: GameState) -> bool:
    """Whether every seat has acted and a declarer can be resolved."""
    hand = state.hand
    assert hand is not None
    return len(hand.bids) == len(Seat)


def resolve_auction(state: GameState) -> GameState:
    """Close the auction: set the declarer, and the contract if the bid settled it, and open
    declaring."""
    hand = state.hand
    assert hand is not None
    winning = highest_bid(hand.bids)
    assert winning is not None, (
        "no bids to resolve - the dealer-must-bid rule makes this unreachable"
    )

    new_state = replace(state, hand=replace(hand, declarer=winning.bidder))
    if winning.contract is not None:
        return _settle_contract(new_state, winning.contract)
    if winning.points is not None:
        return _settle_contract(new_state, STANDARD_CONTRACT)
    return replace(new_state, phase=Phase.DECLARING, to_act=winning.bidder)


def legal_declarations(state: GameState) -> tuple[tuple[str, Trump], ...]:
    """Every contract and trump that the seat to act may name, as ``DeclareContract`` takes them.

    Once the contract is settled only its trump is left. Until then the winner of the auction may
    name any contract that the bid and their hand allow, with its trump if that is theirs to name.
    """
    hand = state.hand
    assert hand is not None and hand.declarer is not None
    trumps = _legal_trumps(state.config)
    if hand.contract is not None:
        return tuple((hand.contract, trump) for trump in trumps)

    winning = highest_bid(hand.bids)
    assert winning is not None
    options: list[tuple[str, Trump]] = []
    for name in sorted(state.config.enabled_contracts):
        contract = get_enabled_contract(name, state.config)
        if contract.requires_partner_confirmation():
            continue
        try:
            contract.validate_bid(winning, hand.hands[hand.declarer], state.config)
        except IllegalMove:
            continue
        if contract.requires_declaration() and contract.declaring_seat(state) == hand.declarer:
            options.extend((name, trump) for trump in trumps)
        else:
            options.append((name, None))
    return tuple(options)


def apply_declaration(state: GameState, move: DeclareContract) -> GameState:
    """Settle the contract, its trump, or both, opening play once nothing is left to name."""
    hand = state.hand
    assert hand is not None
    if seat_of(state, move.actor) != state.to_act:
        raise OutOfTurn(f"{move.actor} is not the declaring seat")
    name = move.contract or hand.contract or STANDARD_CONTRACT
    if (name, move.trump) not in legal_declarations(state):
        trump = "no trump" if move.trump is None else f"{move.trump.name.lower()} as trump"
        raise IllegalMove(f"{name} with {trump} cannot be declared")
    return _settle_contract(replace(state, hand=replace(hand, trump=move.trump)), name)


def _settle_contract(state: GameState, name: str) -> GameState:
    """Play ``name``, asking whoever names its trump for one if that has not been done."""
    assert state.hand is not None
    contract = get_enabled_contract(name, state.config)
    hand = replace(state.hand, contract=name)
    state = replace(state, hand=hand)
    if contract.requires_declaration() and hand.trump is None:
        return replace(state, phase=Phase.DECLARING, to_act=contract.declaring_seat(state))
    return replace(state, phase=Phase.PLAYING, to_act=contract.opening_leader(state))


def _legal_trumps(config: HouseRules) -> tuple[Suit, ...]:
    if config.doubles_are_own_suit:
        return (*NUMBER_SUITS, Suit.DOUBLES)
    return NUMBER_SUITS


def highest_bid(bids: tuple[Bid, ...]) -> Bid | None:
    """The bid currently winning the auction, or ``None`` if nobody has bid. Once the auction is
    settled this is the bid the declarer has to make."""
    return max((b for b in bids if not b.is_pass), key=_rank, default=None)


def _settle_or_advance(state: GameState, actor_seat: Seat) -> GameState:
    if auction_is_settled(state):
        return resolve_auction(state)
    return replace(state, to_act=Seat((actor_seat + 1) % 4))


def _rank(bid: Bid) -> tuple[int, int]:
    if bid.marks is not None:
        return (1, bid.marks)
    assert bid.points is not None
    return (0, bid.points)


def _highest_rank(bids: tuple[Bid, ...]) -> tuple[int, int]:
    highest = highest_bid(bids)
    return _rank(highest) if highest is not None else (0, MINIMUM_BID - 1)


def _dealer_must_bid(state: GameState) -> bool:
    hand = state.hand
    assert hand is not None
    return state.to_act == hand.dealer and len(hand.bids) == 3 and all(b.is_pass for b in hand.bids)
