from __future__ import annotations

import chess

from app import (
    _feedback_for_status,
    _next_pending_puzzle_id,
    _open_store,
    _puzzle_label,
    _puzzle_solution_moves,
    _visible_puzzles,
)
from blunder_preventer.importer import games_to_import as _games_to_import
from blunder_preventer.models import GameRecord
from blunder_preventer.storage import Store


def test_review_statuses_use_icons_in_sidebar_labels() -> None:
    base = {"side_to_move": "white", "black": "Bob", "move_number": 12}

    assert _puzzle_label({**base, "review_status": "new"}) == "Da risolvere · vs Bob · mossa 12"
    assert _puzzle_label({**base, "review_status": "review_2"}) == "❌ · vs Bob · mossa 12"
    assert _puzzle_label({**base, "review_status": "review_1"}) == "⚠️ · vs Bob · mossa 12"
    assert _puzzle_label({**base, "review_status": "resolved"}) == "✅ · vs Bob · mossa 12"


def test_solution_reveal_is_visible_without_changing_review_status() -> None:
    puzzle = {
        "side_to_move": "white",
        "black": "Bob",
        "move_number": 12,
        "review_status": "new",
        "solution_revealed": 1,
    }

    assert _puzzle_label(puzzle) == (
        "Da risolvere · 👁️ Soluzione mostrata · vs Bob · mossa 12"
    )


def test_puzzle_solution_is_capped_at_correct_move_plus_three_plies() -> None:
    puzzle = {
        "fen": chess.STARTING_FEN,
        "solution": '["e4", "e5", "Nf3", "Nc6", "Bb5"]',
        "best_move": "e2e4",
    }

    assert [move.uci() for move in _puzzle_solution_moves(puzzle)] == [
        "e2e4",
        "e7e5",
        "g1f3",
        "b8c6",
    ]


def test_feedback_icon_tracks_review_status() -> None:
    assert _feedback_for_status("resolved") == "success"
    assert _feedback_for_status("review_2") == "error"
    assert _feedback_for_status("review_1") == "warning"
    assert _feedback_for_status("new") is None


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


def test_exercises_can_be_filtered_by_error_type() -> None:
    puzzles = [
        {"id": "opening", "review_status": "new", "error_type": "opening"},
        {"id": "tactical", "review_status": "new", "error_type": "tactical"},
        {"id": "legacy", "review_status": "new", "error_type": None},
    ]

    assert [
        row["id"] for row in _visible_puzzles(puzzles, error_types={"tactical"})
    ] == ["tactical"]
    assert [
        row["id"] for row in _visible_puzzles(puzzles, error_types={"unclassified"})
    ] == ["legacy"]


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
    with Store(tmp_path / "study.sqlite3", "account-a") as store:
        store.save_game_analysis(
            existing, "Alice", "stockfish", 12, 200, []
        )

        assert _games_to_import(store, "Alice", [existing, new], False) == [new]
        assert _games_to_import(store, "Alice", [existing, new], True) == [existing, new]


def test_app_reuses_a_single_personal_account_between_store_sessions(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr("app.DB_PATH", tmp_path / "study.sqlite3")

    with _open_store() as store:
        assert store.account_id == "single-user"
        store.set_setting("last_username", "Alice")

    with _open_store() as reopened:
        assert reopened.get_setting("last_username") == "Alice"
