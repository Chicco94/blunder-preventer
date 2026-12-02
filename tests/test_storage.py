from __future__ import annotations

import psycopg
import pytest

from blunder_preventer.models import GameRecord, Puzzle
from blunder_preventer.storage import StorageError, Store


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


def test_review_status_transitions_and_is_preserved_when_analysis_is_refreshed(
    tmp_path,
) -> None:
    game, puzzle = _records()
    with Store(tmp_path / "study.sqlite3") as store:
        store.save_game_analysis(game, "Alice", "stockfish", 12, 200, [puzzle])
        assert store.list_puzzles("Alice")[0]["review_status"] == "new"

        assert store.save_attempt(puzzle.id, "d2d4", False) == "review_2"
        assert store.list_puzzles("Alice")[0]["review_status"] == "review_2"
        assert store.save_attempt(puzzle.id, "e2e4", True) == "review_1"
        assert store.list_puzzles("Alice")[0]["review_status"] == "review_1"

        store.save_game_analysis(game, "Alice", "stockfish", 14, 200, [puzzle])
        assert store.list_puzzles("Alice")[0]["review_status"] == "review_1"

        assert store.save_attempt(puzzle.id, "e2e4", True) == "resolved"
        assert store.save_attempt(puzzle.id, "d2d4", False) == "review_2"
        assert store.save_attempt(puzzle.id, "e2e4", True) == "review_1"
        assert store.save_attempt(puzzle.id, "e2e4", True) == "resolved"


def test_new_puzzle_can_be_resolved_on_first_correct_attempt(tmp_path) -> None:
    game, puzzle = _records()
    with Store(tmp_path / "study.sqlite3") as store:
        store.save_game_analysis(game, "Alice", "stockfish", 12, 200, [puzzle])
        assert store.save_attempt(puzzle.id, "e2e4", True) == "resolved"


def test_existing_database_is_migrated_with_new_review_status(tmp_path) -> None:
    db_path = tmp_path / "study.sqlite3"
    with Store(db_path) as store:
        game, puzzle = _records()
        store.save_game_analysis(game, "Alice", "stockfish", 12, 200, [puzzle])
        store.connection.execute("DROP INDEX puzzles_review_status_idx")
        store.connection.execute("ALTER TABLE puzzles DROP COLUMN review_status")

    with Store(db_path) as migrated:
        assert migrated.list_puzzles("Alice")[0]["review_status"] == "new"


def test_app_settings_persist_between_store_sessions(tmp_path) -> None:
    db_path = tmp_path / "study.sqlite3"
    with Store(db_path) as store:
        assert store.get_setting("last_username") == ""
        assert store.get_setting("stockfish_path", "fallback.exe") == "fallback.exe"
        store.set_setting("last_username", "Alice")
        store.set_setting("stockfish_path", r"C:\engines\stockfish.exe")
        store.set_setting("show_best_move", "false")

    with Store(db_path) as reopened:
        assert reopened.get_setting("last_username") == "Alice"
        assert reopened.get_setting("stockfish_path") == r"C:\engines\stockfish.exe"
        assert reopened.get_setting("show_best_move") == "false"


def test_game_presence_is_scoped_to_username(tmp_path) -> None:
    game, puzzle = _records()
    with Store(tmp_path / "study.sqlite3") as store:
        store.save_game_analysis(game, "Alice", "stockfish", 12, 200, [puzzle])

        assert store.has_game("alice", game.url)
        assert not store.has_game("Bob", game.url)


def test_store_uses_sqlite_when_database_url_is_not_configured(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)

    with Store(tmp_path / "study.sqlite3") as store:
        assert store.backend == "sqlite"


def test_postgres_backend_translates_placeholders(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with Store(tmp_path / "study.sqlite3") as store:
        store.backend = "postgres"

        assert store._sql("SELECT value FROM settings WHERE key = ?") == (
            "SELECT value FROM settings WHERE key = %s"
        )


def test_postgres_connection_uses_autocommit_and_explicit_transactions(monkeypatch) -> None:
    connect_args = {}
    connection = object()

    def fake_connect(database_url, **kwargs):
        connect_args["database_url"] = database_url
        connect_args.update(kwargs)
        return connection

    monkeypatch.setattr(psycopg, "connect", fake_connect)

    assert Store._connect_postgres("postgresql://db.example.test") is connection
    assert connect_args["autocommit"] is True

    transaction_started = False

    class FakeConnection:
        class Transaction:
            def __enter__(self):
                nonlocal transaction_started
                transaction_started = True

            def __exit__(self, *_):
                return False

        def transaction(self):
            return self.Transaction()

    store = Store.__new__(Store)
    store.backend = "postgres"
    store.connection = FakeConnection()
    with store._transaction():
        pass

    assert transaction_started


def test_postgres_connection_error_does_not_expose_database_url(
    tmp_path, monkeypatch
) -> None:
    password = "test-only-placeholder"
    monkeypatch.setenv(
        "DATABASE_URL",
        f"postgresql://user:{password}@db.example.test:5432/postgres?sslmode=require",
    )

    def fail_connect(*args, **kwargs):
        raise psycopg.OperationalError(f"connection failed for {password}")

    monkeypatch.setattr(psycopg, "connect", fail_connect)

    with pytest.raises(StorageError) as error:
        Store(tmp_path / "study.sqlite3")

    assert password not in str(error.value)
