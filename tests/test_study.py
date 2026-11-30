from __future__ import annotations

from app import _games_to_import, _next_pending_puzzle_id, _visible_puzzles
from blunder_preventer.models import GameRecord
from blunder_preventer.storage import Store


def test_solved_exercises_are_hidden_by_default() -> None:
    puzzles = [
        {"id": "new", "review_status": "new"},
        {"id": "review", "review_status": "review_1"},
        {"id": "solved", "review_status": "resolved"},
    ]

    assert [row["id"] for row in _visible_puzzles(puzzles)] == ["new", "review"]
    assert [row["id"] for row in _visible_puzzles(puzzles, show_solved=True)] == [
        "new",
        "review",
        "solved",
    ]


def test_next_puzzle_advances_in_sidebar_order_and_skips_resolved() -> None:
    puzzles = [
        {"id": "first", "review_status": "new"},
        {"id": "second", "review_status": "resolved"},
        {"id": "third", "review_status": "review_2"},
    ]

    assert _next_pending_puzzle_id(puzzles, "first", "review_2") == "third"
    assert _next_pending_puzzle_id(puzzles, "third", "review_1") == "first"


def test_completed_last_puzzle_returns_no_next_selection() -> None:
    puzzles = [{"id": "only", "review_status": "new"}]

    assert _next_pending_puzzle_id(puzzles, "only", "resolved") is None


def test_unresolved_last_puzzle_is_kept_when_no_other_exercise_exists() -> None:
    puzzles = [{"id": "only", "review_status": "new"}]

    assert _next_pending_puzzle_id(puzzles, "only", "review_2") == "only"


def test_game_import_skips_existing_games_unless_forced(tmp_path) -> None:
    existing = GameRecord("existing", "", "Alice", "Bob", 1, "rapid", "win")
    new = GameRecord("new", "", "Alice", "Bob", 2, "rapid", "win")
    with Store(tmp_path / "study.sqlite3") as store:
        store.save_game_analysis(
            existing, "Alice", "stockfish", 12, 200, []
        )

        assert _games_to_import(store, "Alice", [existing, new], False) == [new]
        assert _games_to_import(store, "Alice", [existing, new], True) == [existing, new]
