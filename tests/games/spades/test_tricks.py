from __future__ import annotations

import pytest

from tricksy.games.spades.cards import DeckName
from tricksy.games.spades.state import HandState, PlayedCard, Seat, Trick
from tricksy.games.spades.tricks import legal_plays, spades_broken, trick_winner

from ._helpers import cards


def trick(text: str) -> Trick:
    """Played in order from North."""
    return Trick(tuple(PlayedCard(Seat(i), card) for i, card in enumerate(cards(text))))


@pytest.mark.parametrize(
    ("deck", "played", "winner"),
    [
        ("standard", "5H TH 2H 9H", Seat.EAST),
        # A higher card of another suit is thrown away.
        ("standard", "5H AD KC 2H", Seat.NORTH),
        ("standard", "AH KH 2S QH", Seat.SOUTH),
        ("standard", "AH 3S 2S KH", Seat.EAST),
        ("standard", "4S KS AH QS", Seat.EAST),
        ("standard", "2D AD 3D 4D", Seat.EAST),
        ("jokers", "AS 2S LJ BJ", Seat.WEST),
        ("jokers", "AS KS 2S QS", Seat.SOUTH),
        ("jokers", "AD LJ 3S KD", Seat.EAST),
        # 2D is a low diamond in this deck, and a high spade in the next.
        ("jokers", "3D 2D 4D AD", Seat.WEST),
        ("jokers_and_deuces", "3D 2D 4D AD", Seat.EAST),
        ("jokers_and_deuces", "2S 2D AS KS", Seat.EAST),
        ("jokers_and_deuces", "2D AD LJ KD", Seat.SOUTH),
    ],
)
def test_who_takes_a_trick(deck: DeckName, played: str, winner: Seat) -> None:
    assert trick_winner(trick(played), deck) is winner


@pytest.mark.parametrize(
    ("deck", "held", "played", "broken", "allowed"),
    [
        ("standard", "2H AH KS 3D", "5H", False, "2H AH"),
        ("standard", "KS 3D 4C", "5H", False, "KS 3D 4C"),
        ("standard", "KS 3D 4C", "", False, "3D 4C"),
        ("standard", "KS 3D 4C", "", True, "KS 3D 4C"),
        ("standard", "KS 3S", "", False, "KS 3S"),
        # A joker follows a spade, and may not be thrown on another suit that can be followed.
        ("jokers", "BJ 3D", "5S", False, "BJ"),
        ("jokers", "BJ 3D", "5D", False, "3D"),
        ("jokers", "3D 2H", "LJ", False, "3D 2H"),
        ("jokers", "BJ LJ 4C", "", False, "4C"),
        # So does 2D, which is then no diamond.
        ("jokers", "2D 4C", "5D", False, "2D"),
        ("jokers_and_deuces", "2D 4C", "5D", False, "2D 4C"),
        ("jokers_and_deuces", "2D 4C", "5S", False, "2D"),
        ("jokers_and_deuces", "2D 4C", "", False, "4C"),
        ("jokers_and_deuces", "4D 5S", "2D", False, "5S"),
    ],
)
def test_what_may_be_played(
    deck: DeckName, held: str, played: str, broken: bool, allowed: str
) -> None:
    assert legal_plays(cards(held), trick(played), deck, broken=broken) == cards(allowed)


@pytest.mark.parametrize(
    ("deck", "completed", "current", "broken"),
    [
        ("standard", (), "", False),
        ("standard", ("5H 6H 7H 8H",), "9H AC", False),
        ("standard", ("5H 6H 2S 8H",), "", True),
        # At once, and not only when the trick is finished.
        ("standard", (), "5H 2S", True),
        # A lead counts too, by somebody with nothing else.
        ("standard", (), "5S", True),
        ("standard", ("5S 6S 7S 8H",), "", True),
        ("jokers", (), "5H LJ", True),
        ("jokers", (), "5H 2D", False),
        ("jokers_and_deuces", (), "5H 2D", True),
        ("jokers_and_deuces", (), "2D", True),
    ],
)
def test_when_spades_are_broken(
    deck: DeckName, completed: tuple[str, ...], current: str, broken: bool
) -> None:
    hand = HandState(
        dealer=Seat.WEST,
        hands={},
        completed_tricks=tuple(map(trick, completed)),
        current_trick=trick(current),
    )
    assert spades_broken(hand, deck) is broken
