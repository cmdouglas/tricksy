from __future__ import annotations

from .recorded_games import (
    PATH,
    REVIEW_PATH,
    SPADES_PATH,
    record,
    record_review,
    record_spades,
)


def test_the_web_client_is_tested_against_views_as_they_are_now() -> None:
    how = "run: uv run python -m tests.web.recorded_games"
    assert PATH.read_text() == record(), how
    assert REVIEW_PATH.read_text() == record_review(), how
    assert SPADES_PATH.read_text() == record_spades(), how
