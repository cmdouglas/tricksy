from __future__ import annotations

import pytest

from tricksy.games.spades.cards import (
    BIG_JOKER,
    DECK_NAMES,
    DECKS,
    Card,
    DeckName,
    Rank,
    Suit,
    parse,
    strength,
    suit_of,
)


@pytest.mark.parametrize("deck", DECK_NAMES)
def test_a_deck_has_52_different_cards_whose_names_read_back(deck: DeckName) -> None:
    assert len(set(DECKS[deck])) == len(DECKS[deck]) == 52
    assert [parse(str(card)) for card in DECKS[deck]] == list(DECKS[deck])


def test_the_jokers_replace_two_twos() -> None:
    standard = {str(card) for card in DECKS["standard"]}
    for deck in ("jokers", "jokers_and_deuces"):
        names = {str(card) for card in DECKS[deck]}
        assert standard - names == {"2C", "2H"}
        assert names - standard == {"BJ", "LJ"}


@pytest.mark.parametrize(
    ("deck", "highest_first"),
    [
        ("standard", "AS KS QS JS TS 9S 8S 7S 6S 5S 4S 3S 2S"),
        ("jokers", "BJ LJ 2S AS KS QS JS TS 9S 8S 7S 6S 5S 4S 3S"),
        ("jokers_and_deuces", "BJ LJ 2D 2S AS KS QS JS TS 9S 8S 7S 6S 5S 4S 3S"),
    ],
)
def test_which_cards_are_spades_and_in_what_order(deck: DeckName, highest_first: str) -> None:
    spades = [card for card in DECKS[deck] if suit_of(card, deck) is Suit.SPADES]
    spades.sort(key=lambda card: strength(card, deck), reverse=True)
    assert " ".join(map(str, spades)) == highest_first


@pytest.mark.parametrize("deck", DECK_NAMES)
def test_no_two_cards_of_a_suit_are_equally_high(deck: DeckName) -> None:
    assert len({(suit_of(card, deck), strength(card, deck)) for card in DECKS[deck]}) == 52


@pytest.mark.parametrize("text", ["", "Q", "10H", "1S", "QX", "SQ", "XJ", "JJ", "QS QH"])
def test_what_is_not_a_card(text: str) -> None:
    with pytest.raises(ValueError, match="not a card"):
        parse(text)


def test_a_card_may_be_written_in_lower_case() -> None:
    assert parse(" qs ") == Card(Rank.QUEEN, Suit.SPADES)
    assert parse("bj") == BIG_JOKER


def test_a_joker_is_only_ever_a_spade() -> None:
    with pytest.raises(ValueError, match="joker"):
        Card(Rank.BIG_JOKER, Suit.HEARTS)
