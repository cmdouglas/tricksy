"""Spades from the CLI (ROADMAP.md 9.4): what it shows, what may be typed, and a whole game."""

from __future__ import annotations

import argparse
import re
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tricksy.cli import context
from tricksy.cli.kinds import CannotSay, spades
from tricksy.cli.main import main
from tricksy.games.spades.house_rules import HouseRules
from tricksy.games.spades.projection import project

from ..games.spades._helpers import PLAYERS, random_game
from ._helpers import play_full_game_via_cli, run_json

_PROFILES = ("alice", "bob", "carol", "dave")


def _trick(winner: int) -> dict[str, Any]:
    return {"plays": [], "winner": winner}


_BIDS = [
    {"seat": 1, "tricks": 3, "blind": False},
    {"seat": 2, "tricks": 0, "blind": False},
    {"seat": 3, "tricks": 2, "blind": False},
    {"seat": 0, "tricks": 4, "blind": False},
]

_VIEW: dict[str, Any] = {
    "game_id": "ABCD",
    "phase": "PLAYING",
    "seat": 0,
    "dealer": 0,
    "to_act": 0,
    "scores": {
        "north_south": {"points": 62, "bags": 1},
        "east_west": {"points": -50, "bags": 0},
    },
    "bids": _BIDS,
    "hand": ["2C", "TH", "AS", "KH", "LJ", "3D", "9S"],
    "hand_is_hidden": False,
    "spades_broken": True,
    "current_trick": {"plays": [{"seat": 3, "card": "QH"}], "winner": None},
    "completed_tricks": [_trick(1), _trick(0), _trick(3)],
    "last_hand": {
        "dealer": 3,
        "bids": _BIDS,
        "completed_tricks": [_trick(seat) for seat in [0] * 5 + [1] * 4 + [3] * 4],
        "results": {
            "north_south": {
                "bid_points": 40,
                "nil_points": 100,
                "bags": 1,
                "penalty": -100,
                "points": 41,
            },
            "east_west": {
                "bid_points": -50,
                "nil_points": 0,
                "bags": 0,
                "penalty": 0,
                "points": -50,
            },
        },
    },
    "legal_moves": [{"kind": "PLAY_CARD", "card": "TH"}, {"kind": "PLAY_CARD", "card": "KH"}],
}


def test_a_table_in_play() -> None:
    assert (
        spades.render_view(_VIEW)
        == """\
phase: PLAYING
dealer: north
score: NS 62 (1 bag) - EW -50 (0 bags)
last hand: NS bid nil+4, took 5: +41 (bid +40, nil +100, bags +1, penalty -100)
last hand: EW bid 3+2, took 8: -50
to_act: north (you)

bids:
  east: 3, taken 1
  south: nil, taken 0
  west: 2, taken 1
  north: 4, taken 1
spades broken: yes

hand: LJ AS 9S   KH TH   3D   2C

current trick:
  west: QH
completed tricks: 3

legal moves:
  tricksy play ABCD KH
  tricksy play ABCD TH"""
    )


def test_bids_are_offered_as_they_are_typed() -> None:
    commands = [
        spades.move_command(move, "ABCD")
        for move in (
            {"kind": "BID", "tricks": 0, "blind": False},
            {"kind": "BID", "tricks": 4, "blind": False},
            {"kind": "LOOK"},
            {"kind": "BID", "tricks": 0, "blind": True},
        )
    ]
    assert commands == [
        "tricksy bid ABCD nil",
        "tricksy bid ABCD 4",
        "tricksy bid ABCD look",
        "tricksy bid ABCD blind-nil",
    ]


def test_no_state_of_a_game_fails_to_render_or_shows_a_hidden_card() -> None:
    states, _ = random_game(HouseRules(points_to_win=100, losing_score=-100, deck="jokers"), seed=6)
    for state in states:
        for seat, player in PLAYERS.items():
            # The hand before used the same cards, and is not drawn card by card.
            text = spades.render_view(project(state, player))
            if state.hand is None:
                assert "hand: (no hand dealt yet)" in text
                continue
            shown = set(re.findall(r"\b(?:[2-9TJQKA][SHDC]|BJ|LJ)\b", text))
            others = {str(c) for s, held in state.hand.hands.items() if s != seat for c in held}
            assert not shown & others
            assert shown >= {str(card) for card in state.hand.hands[seat]}


@pytest.mark.parametrize(("token", "tricks"), [("4", 4), ("nil", 0), ("NIL", 0), ("0", 0)])
def test_a_bid(token: str, tricks: int) -> None:
    assert spades.parse_bid(token, None) == {"kind": "BID", "tricks": tricks}


@pytest.mark.parametrize(("token", "contract"), [("pass", None), ("2-marks", None), ("4", "nello")])
def test_a_bid_from_the_other_game(token: str, contract: str | None) -> None:
    with pytest.raises(CannotSay):
        spades.parse_bid(token, contract)


def test_every_house_rule_has_a_flag() -> None:
    parser = argparse.ArgumentParser()
    spades.add_house_rule_flags(parser)
    typed = "--points 300 --no-nil --bags 5 --bag-penalty 0 --losing-score -200 --deck jokers "
    typed += "--lowest-club-leads --blind-nil 150"

    assert spades.house_rules_body(parser.parse_args([])) == {}
    assert spades.house_rules_body(parser.parse_args(typed.split())) == {
        "points_to_win": 300,
        "nil": False,
        "bags_per_penalty": 5,
        "bag_penalty": 0,
        "losing_score": -200,
        "deck": "jokers",
        "lowest_club_leads": True,
        "blind_nil_behind": 150,
    }


# -- against the real API --------------------------------------------------------------------


@pytest.fixture
def cli(
    cli_app_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> pytest.CaptureFixture[str]:
    monkeypatch.setattr(context, "transport_factory", lambda url: cli_app_client)
    for profile in _PROFILES:
        assert main(["--profile", profile, "register", profile, "--password", "long-enough"]) == 0
    capsys.readouterr()
    return capsys


def _run(cli: pytest.CaptureFixture[str], profile: str, command: str) -> tuple[int, str]:
    """The exit code, and whatever was printed."""
    code = main(["--profile", profile, *command.split()])
    printed = cli.readouterr()
    return code, printed.out + printed.err


def _table(cli: pytest.CaptureFixture[str], flags: str = "") -> str:
    create = f"--profile alice --json create-game --game spades {flags}"
    code = str(run_json(create.split(), cli)["game_id"])
    for profile, seat in zip(_PROFILES[1:], ("east", "south", "west"), strict=True):
        assert _run(cli, profile, f"join {code} --seat {seat}")[0] == 0
    return code


def test_four_people_play_a_whole_game(cli: pytest.CaptureFixture[str]) -> None:
    code = _table(cli, "--points 100 --losing-score -100")
    # North deals. North and south bid what nobody can take, so one hand is enough.
    for profile, bid in (("bob", "1"), ("carol", "13"), ("dave", "nil"), ("alice", "13")):
        exit_code, text = _run(cli, profile, f"bid {code} {bid}")
        assert exit_code == 0, text
    assert "  west: nil, taken 0" in text

    final = play_full_game_via_cli(list(_PROFILES), code, cli)

    assert final["status"] == "COMPLETE"
    assert final["view"]["scores"]["north_south"]["points"] == -260
    _, text = _run(cli, "alice", f"status {code}")
    assert "last hand: NS bid 13+13, took " in text
    assert f"{code}  spades  COMPLETE  north" in _run(cli, "alice", "games")[1]


@pytest.mark.parametrize(
    ("command", "exit_code", "says"),
    [
        ("bid {} pass", 2, "expected a number of tricks, 'nil'"),
        ("bid {} 14", 1, "tricks: Input should be less than or equal to 13"),
        ("declare {} trump=fives", 2, "nothing to declare in spades"),
        ("play {} QS --declare fives", 2, "--declare is not for spades"),
        ("play {} 6-4", 4, "not a card"),
        ("play {} QS", 4, "not legal during bidding"),
    ],
)
def test_a_mistake_is_explained(
    cli: pytest.CaptureFixture[str], command: str, exit_code: int, says: str
) -> None:
    code = _table(cli)

    got, text = _run(cli, "bob", command.format(code))

    assert got == exit_code, text
    assert says in text


def test_rule_sets_and_open_tables_keep_the_games_apart(cli: pytest.CaptureFixture[str]) -> None:
    saved = run_json(
        [
            "--profile",
            "alice",
            "--json",
            "rules",
            "save",
            "Fridays",
            "--game",
            "spades",
            "--points",
            "300",
        ],
        cli,
    )
    rules = saved["rule_set_id"]
    listed = _run(cli, "alice", "rules list")[1]
    assert f"{rules}  Fridays  spades  (to 300, deck=standard)" in listed

    exit_code, text = _run(cli, "alice", f"rules replace {rules} Fridays --marks 5")
    assert (exit_code, "house rules for texas42, and this is spades" in text) == (2, True)
    exit_code, text = _run(cli, "alice", f"rules replace {rules} Fridays --deck jokers")
    assert (exit_code, "deck=jokers" in text) == (0, True)
    assert _run(cli, "alice", "create-game --points 300")[0] == 2
    assert _run(cli, "alice", f"create-game --rule-set {rules}")[0] == 4

    exit_code, text = _run(cli, "alice", f"create-game --game spades --rule-set {rules}")
    assert exit_code == 0
    code = text.split()[1]
    assert f"Game {code} - spades - WAITING" in _run(cli, "bob", "open --game spades")[1]
    assert _run(cli, "bob", "open")[1] == "(no open games)\n"
