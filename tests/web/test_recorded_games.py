from __future__ import annotations

from .recorded_games import PATH, record


def test_the_web_client_is_tested_against_views_as_they_are_now() -> None:
    assert PATH.read_text() == record(), "run: uv run python -m tests.web.recorded_games"
