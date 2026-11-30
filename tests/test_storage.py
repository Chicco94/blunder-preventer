from __future__ import annotations

from blunder_preventer.models import GameRecord, Puzzle
from blunder_preventer.storage import Store


def _records() -> tuple[GameRecord, Puzzle]:
    game = GameRecord(
        url="game",
        pgn='[White "Alice"]\n[Black "Bob"]\n\n1. e4 *',
        white="Alice",
        black="Bob",
        end_time=1,
        time_class="rapid",
        result="win",
    )
    puzzle = Puzzle(
        id="puzzle",
        game_url=game.url,
        username="Alice",
        played_at=game.end_time,
        white=game.white,
        black=game.black,
        result=game.result,
        move_number=1,
        fen="start-position",
        side_to_move="white",
        best_move="e2e4",
        solution=("e4",),
        played_move="d2d4",
        category="blunder",
        best_score_cp=300,
        played_score_cp=0,
        regret_cp=300,
    )
    return game, puzzle


def test_storage_caches_analysis_attempts_and_deletes_user_data(tmp_path) -> None:
    game, puzzle = _records()
    with Store(tmp_path / "study.sqlite3") as store:
        assert store.needs_analysis(game, "Alice", "stockfish", 12, 200)
        store.save_game_analysis(game, "Alice", "stockfish", 12, 200, [puzzle])
        assert not store.needs_analysis(game, "alice", "stockfish", 12, 200)
        assert store.needs_analysis(game, "alice", "stockfish", 14, 200)
        store.save_attempt(puzzle.id, "e2e4", True)

        rows = store.list_puzzles("ALICE")
        assert len(rows) == 1
        assert rows[0]["attempts"] == 1
        assert rows[0]["correct_attempts"] == 1
        assert store.analyzed_game_count("alice") == 1

        store.save_game_analysis(game, "Alice", "stockfish", 14, 200, [puzzle])
        assert store.list_puzzles("Alice")[0]["attempts"] == 1

        store.delete_user_data("Alice")
        assert store.list_puzzles("Alice") == []
        assert store.analyzed_game_count("Alice") == 0
