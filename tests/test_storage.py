from __future__ import annotations

import psycopg
import pytest

from blunder_preventer.models import GameRecord, Puzzle
from blunder_preventer.storage import (
    StorageError,
    Store,
    configured_database_url,
)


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
        error_type="tactical",
        opponent_move="e7e5",
        opponent_reply="g8f6",
    )
    return game, puzzle


def test_storage_caches_analysis_attempts_and_deletes_user_data(tmp_path) -> None:
    game, puzzle = _records()
    with Store(tmp_path / "study.sqlite3", "account-a") as store:
        assert store.needs_analysis(game, "Alice", "stockfish", 12, 200)
        store.save_game_analysis(game, "Alice", "stockfish", 12, 200, [puzzle])
        assert not store.needs_analysis(game, "alice", "stockfish", 12, 200)
        assert store.needs_analysis(game, "alice", "stockfish", 14, 200)
        store.save_attempt(puzzle.id, "e2e4", True)

        rows = store.list_puzzles("ALICE")
        assert len(rows) == 1
        assert rows[0]["opponent_move"] == "e7e5"
        assert rows[0]["opponent_reply"] == "g8f6"
        assert rows[0]["error_type"] == "tactical"
        assert rows[0]["attempts"] == 1
        assert rows[0]["correct_attempts"] == 1
        assert store.analyzed_game_count("alice") == 1

        store.save_game_analysis(game, "Alice", "stockfish", 14, 200, [puzzle])
        assert store.list_puzzles("Alice")[0]["attempts"] == 1

        store.delete_user_data("Alice")
        assert store.list_puzzles("Alice") == []
        assert store.analyzed_game_count("Alice") == 0


def test_storage_adds_opponent_move_column_to_existing_database(tmp_path) -> None:
    database_path = tmp_path / "study.sqlite3"
    with Store(database_path, "account-a") as store:
        store._execute("ALTER TABLE account_puzzles DROP COLUMN opponent_move")
        store._execute("ALTER TABLE account_puzzles DROP COLUMN opponent_reply")
        store._execute("ALTER TABLE account_puzzles DROP COLUMN error_type")

    with Store(database_path, "account-a") as store:
        columns = store._execute("PRAGMA table_info(account_puzzles)").fetchall()

    assert "opponent_move" in {row["name"] for row in columns}
    assert "opponent_reply" in {row["name"] for row in columns}
    assert "error_type" in {row["name"] for row in columns}


def test_storage_migrates_solution_revealed_column(tmp_path) -> None:
    database_path = tmp_path / "study.sqlite3"
    with Store(database_path, "account-a") as store:
        store._execute("ALTER TABLE account_puzzles DROP COLUMN solution_revealed")

    with Store(database_path, "account-a") as store:
        columns = store._execute("PRAGMA table_info(account_puzzles)").fetchall()
        assert "solution_revealed" in {row["name"] for row in columns}


def test_review_status_transitions_and_is_preserved_when_analysis_is_refreshed(
    tmp_path,
) -> None:
    game, puzzle = _records()
    with Store(tmp_path / "study.sqlite3", "account-a") as store:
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


def test_revealing_solution_is_persisted_without_resolving_puzzle(tmp_path) -> None:
    game, puzzle = _records()
    with Store(tmp_path / "study.sqlite3", "account-a") as store:
        store.save_game_analysis(game, "Alice", "stockfish", 12, 200, [puzzle])
        store.mark_solution_revealed(puzzle.id)

        revealed = store.list_puzzles("Alice")[0]
        assert revealed["solution_revealed"] == 1
        assert revealed["review_status"] == "new"

        store.save_game_analysis(game, "Alice", "stockfish", 14, 200, [puzzle])
        refreshed = store.list_puzzles("Alice")[0]
        assert refreshed["solution_revealed"] == 1
        assert refreshed["review_status"] == "new"


def test_revealing_missing_solution_raises_a_value_error(tmp_path) -> None:
    with Store(tmp_path / "study.sqlite3", "account-a") as store:
        with pytest.raises(ValueError, match="Esercizio non trovato"):
            store.mark_solution_revealed("missing")


def test_new_puzzle_can_be_resolved_on_first_correct_attempt(tmp_path) -> None:
    game, puzzle = _records()
    with Store(tmp_path / "study.sqlite3", "account-a") as store:
        store.save_game_analysis(game, "Alice", "stockfish", 12, 200, [puzzle])
        assert store.save_attempt(puzzle.id, "e2e4", True) == "resolved"


def test_existing_database_is_migrated_with_new_review_status(tmp_path) -> None:
    db_path = tmp_path / "study.sqlite3"
    with Store(db_path, "account-a") as store:
        game, puzzle = _records()
        store.save_game_analysis(game, "Alice", "stockfish", 12, 200, [puzzle])
        store.connection.execute("DROP INDEX puzzles_review_status_idx")
        store.connection.execute("ALTER TABLE puzzles DROP COLUMN review_status")

    with Store(db_path, "account-a") as migrated:
        assert migrated.list_puzzles("Alice")[0]["review_status"] == "new"


def test_app_settings_persist_between_store_sessions(tmp_path) -> None:
    db_path = tmp_path / "study.sqlite3"
    with Store(db_path, "account-a") as store:
        assert store.get_setting("last_username") == ""
        store.set_setting("last_username", "Alice")
        store.set_setting("show_best_move", "false")

    with Store(db_path, "account-a") as reopened:
        assert reopened.get_setting("last_username") == "Alice"
        assert reopened.get_setting("show_best_move") == "false"


def test_game_presence_is_scoped_to_username(tmp_path) -> None:
    game, puzzle = _records()
    with Store(tmp_path / "study.sqlite3", "account-a") as store:
        store.save_game_analysis(game, "Alice", "stockfish", 12, 200, [puzzle])

        assert store.has_game("alice", game.url)
        assert not store.has_game("Bob", game.url)


def test_games_puzzles_attempts_and_settings_are_isolated_by_account(tmp_path) -> None:
    game, puzzle = _records()
    db_path = tmp_path / "study.sqlite3"
    with Store(db_path, "account-a", "alice@example.com", "Alice") as first:
        first.save_game_analysis(game, "Alice", "stockfish", 12, 200, [puzzle])
        first.set_setting("last_username", "Alice")

    with Store(db_path, "account-b", "bob@example.com", "Bob") as second:
        assert second.list_puzzles("Alice") == []
        assert not second.has_game("Alice", game.url)
        assert second.get_setting("last_username") == ""

        second.save_game_analysis(game, "Alice", "stockfish", 12, 200, [puzzle])
        second.save_attempt(puzzle.id, "e2e4", True)
        second.set_setting("last_username", "Bob")
        assert second.list_puzzles("Alice")[0]["attempts"] == 1

    with Store(db_path, "account-a") as first:
        assert first.list_puzzles("Alice")[0]["attempts"] == 0
        assert first.get_setting("last_username") == "Alice"
        first.delete_user_data("Alice")
        assert first.list_puzzles("Alice") == []

    with Store(db_path, "account-b") as second:
        assert len(second.list_puzzles("Alice")) == 1
        assert second.get_setting("last_username") == "Bob"


def test_existing_legacy_records_are_not_assigned_to_new_accounts(tmp_path) -> None:
    db_path = tmp_path / "study.sqlite3"
    with Store(db_path, "legacy-seed") as legacy:
        legacy.connection.execute(
            """
            INSERT INTO games (url, username, pgn, end_time)
            VALUES ('legacy-game', 'alice', 'legacy-pgn', 1)
            """
        )
        legacy.connection.commit()

    with Store(db_path, "new-account") as current:
        assert current.list_puzzles("alice") == []
        legacy_game = current.connection.execute(
            "SELECT username FROM games WHERE url = 'legacy-game'"
        ).fetchone()
        assert legacy_game["username"] == "alice"


def test_store_uses_sqlite_when_database_url_is_not_configured(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr("blunder_preventer.storage._streamlit_database_url", lambda: "")

    with Store(tmp_path / "study.sqlite3", "account-a") as store:
        assert store.backend == "sqlite"


def test_database_url_uses_environment_before_streamlit_secrets(monkeypatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://environment.example/db")
    monkeypatch.setattr(
        "blunder_preventer.storage._streamlit_database_url",
        lambda: "postgresql://secrets.example/db",
    )

    assert configured_database_url() == "postgresql://environment.example/db"


def test_database_url_falls_back_to_streamlit_secrets(monkeypatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(
        "blunder_preventer.storage._streamlit_database_url",
        lambda: "postgresql://secrets.example/db",
    )

    assert configured_database_url() == "postgresql://secrets.example/db"


def test_postgres_schema_initialization_runs_once_per_database_process(monkeypatch) -> None:
    monkeypatch.setattr(
        "blunder_preventer.storage._INITIALIZED_POSTGRES_DATABASES",
        set(),
    )
    store = Store.__new__(Store)
    store.backend = "postgres"
    store._database_key = "database-hash"
    schema_initializations = []
    store._initialize_schema = lambda: schema_initializations.append("initialized")

    store._initialize()
    store._initialize()

    assert schema_initializations == ["initialized"]


def test_postgres_account_registration_runs_once_per_account_process(monkeypatch) -> None:
    monkeypatch.setattr(
        "blunder_preventer.storage._REGISTERED_POSTGRES_ACCOUNTS",
        set(),
    )
    store = Store.__new__(Store)
    store.backend = "postgres"
    store._database_key = "database-hash"
    store.account_id = "single-user"
    registrations = []
    store._upsert_account = lambda email, display_name: registrations.append(
        (email, display_name)
    )

    store._register_account("owner@example.com", "Owner")
    store._register_account("owner@example.com", "Owner")

    assert registrations == [("owner@example.com", "Owner")]


def test_postgres_backend_translates_placeholders(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with Store(tmp_path / "study.sqlite3", "account-a") as store:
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
        Store(tmp_path / "study.sqlite3", "account-a")

    assert password not in str(error.value)
