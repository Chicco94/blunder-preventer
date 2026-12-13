"""SQLite and PostgreSQL storage for games, puzzles, and study attempts."""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from threading import Lock
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from psycopg import Connection

from .models import GameRecord, Puzzle


class StorageError(OSError):
    """Raised when the configured database cannot be reached or initialized."""


PERSONAL_ACCOUNT_ID = "single-user"
_POSTGRES_INITIALIZATION_LOCK = Lock()
_INITIALIZED_POSTGRES_DATABASES: set[str] = set()
_REGISTERED_POSTGRES_ACCOUNTS: set[tuple[str, str]] = set()


def _streamlit_database_url() -> str:
    import streamlit as st
    from streamlit.errors import StreamlitSecretNotFoundError

    try:
        value = st.secrets.get("DATABASE_URL", "")
    except StreamlitSecretNotFoundError:
        return ""
    if not isinstance(value, str):
        raise StorageError("DATABASE_URL deve essere una stringa.")
    return value.strip()


def configured_database_url() -> str:
    """Read the database URL from the environment or Streamlit secrets."""
    database_url = os.environ.get("DATABASE_URL", "").strip()
    return database_url or _streamlit_database_url()


class Store:
    """Manage the configured database; callers own the store context."""

    REVIEW_LABELS = {
        "new": "Da risolvere",
        "review_2": "Da rivedere 2",
        "review_1": "Da rivedere 1",
        "resolved": "Risolto",
    }

    def __init__(
        self,
        path: str | Path,
        account_id: str,
        email: str = "",
        display_name: str = "",
    ):
        if not account_id.strip():
            raise ValueError("L'identificativo dell'account non può essere vuoto.")
        self.path = Path(path)
        self.account_id = account_id
        database_url = configured_database_url()
        self.backend = "postgres" if database_url else "sqlite"
        if database_url:
            self._database_key = hashlib.sha256(database_url.encode("utf-8")).hexdigest()
            self.connection = self._connect_postgres(database_url)
        else:
            self._database_key = ""
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.connection = sqlite3.connect(self.path)
            self.connection.row_factory = sqlite3.Row
        try:
            self._initialize()
            self._register_account(email, display_name)
        except (sqlite3.Error, StorageError):
            self.connection.close()
            raise

    @staticmethod
    def _connect_postgres(database_url: str) -> Connection[Any]:
        try:
            import psycopg
        except ImportError as exc:
            raise StorageError(
                "Per usare PostgreSQL installa le dipendenze del progetto aggiornate."
            ) from exc

        try:
            from psycopg.rows import dict_row

            return psycopg.connect(
                database_url,
                autocommit=True,
                row_factory=dict_row,
            )
        except psycopg.Error:
            raise StorageError(
                "Connessione a PostgreSQL non riuscita. Verifica DATABASE_URL e la rete."
            ) from None

    def _sql(self, query: str) -> str:
        return query.replace("?", "%s") if self.backend == "postgres" else query

    def _execute(self, query: str, params: tuple[Any, ...] = ()):
        if self.backend == "sqlite":
            return self.connection.execute(query, params)
        import psycopg

        try:
            return self.connection.execute(self._sql(query), params)
        except psycopg.Error as exc:
            raise StorageError(
                f"Operazione PostgreSQL non riuscita ({type(exc).__name__})."
            ) from None

    def _executemany(self, query: str, params: list[tuple[Any, ...]]):
        if self.backend == "sqlite":
            cursor = self.connection.cursor()
            cursor.executemany(query, params)
            return cursor
        import psycopg

        try:
            cursor = self.connection.cursor()
            cursor.executemany(self._sql(query), params)
            return cursor
        except psycopg.Error as exc:
            raise StorageError(
                f"Operazione PostgreSQL non riuscita ({type(exc).__name__})."
            ) from None

    @contextmanager
    def _transaction(self) -> Iterator[None]:
        if self.backend == "sqlite":
            with self.connection:
                yield
            return

        import psycopg

        try:
            with self.connection.transaction():
                yield
        except psycopg.Error as exc:
            raise StorageError(
                f"Transazione PostgreSQL non riuscita ({type(exc).__name__})."
            ) from None

    def _initialize(self) -> None:
        if self.backend == "sqlite":
            self._initialize_schema()
            return

        with _POSTGRES_INITIALIZATION_LOCK:
            if self._database_key in _INITIALIZED_POSTGRES_DATABASES:
                return
            self._initialize_schema()
            _INITIALIZED_POSTGRES_DATABASES.add(self._database_key)

    def _initialize_schema(self) -> None:
        attempt_id_type = (
            "INTEGER PRIMARY KEY AUTOINCREMENT"
            if self.backend == "sqlite"
            else "BIGSERIAL PRIMARY KEY"
        )
        attempted_at_default = (
            "CURRENT_TIMESTAMP"
            if self.backend == "sqlite"
            else "CURRENT_TIMESTAMP::text"
        )
        created_at_default = (
            "CURRENT_TIMESTAMP"
            if self.backend == "sqlite"
            else "CURRENT_TIMESTAMP::text"
        )
        statements = [
            """
            CREATE TABLE IF NOT EXISTS games (
                url TEXT PRIMARY KEY,
                username TEXT NOT NULL,
                pgn TEXT NOT NULL,
                end_time INTEGER NOT NULL,
                analyzed_engine TEXT,
                analyzed_depth INTEGER,
                analyzed_threshold INTEGER
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS puzzles (
                id TEXT PRIMARY KEY,
                game_url TEXT NOT NULL REFERENCES games(url) ON DELETE CASCADE,
                username TEXT NOT NULL,
                played_at INTEGER NOT NULL,
                white TEXT NOT NULL,
                black TEXT NOT NULL,
                result TEXT NOT NULL,
                move_number INTEGER NOT NULL,
                fen TEXT NOT NULL,
                side_to_move TEXT NOT NULL,
                best_move TEXT NOT NULL,
                solution TEXT NOT NULL,
                played_move TEXT NOT NULL,
                error_type TEXT,
                opponent_move TEXT,
                opponent_reply TEXT,
                category TEXT NOT NULL,
                best_score_cp INTEGER NOT NULL,
                played_score_cp INTEGER NOT NULL,
                regret_cp INTEGER NOT NULL
            )
            """,
            f"""
            CREATE TABLE IF NOT EXISTS attempts (
                id {attempt_id_type},
                puzzle_id TEXT NOT NULL REFERENCES puzzles(id) ON DELETE CASCADE,
                attempted_at TEXT NOT NULL DEFAULT {attempted_at_default},
                move_uci TEXT NOT NULL,
                is_correct INTEGER NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS app_settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
            """,
            "CREATE INDEX IF NOT EXISTS puzzles_username_idx ON puzzles(username)",
            "CREATE INDEX IF NOT EXISTS attempts_puzzle_idx ON attempts(puzzle_id)",
            f"""
            CREATE TABLE IF NOT EXISTS account_users (
                account_id TEXT PRIMARY KEY,
                email TEXT NOT NULL,
                display_name TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT {created_at_default}
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS account_games (
                account_id TEXT NOT NULL REFERENCES account_users(account_id) ON DELETE CASCADE,
                url TEXT NOT NULL,
                username TEXT NOT NULL,
                pgn TEXT NOT NULL,
                end_time INTEGER NOT NULL,
                analyzed_engine TEXT,
                analyzed_depth INTEGER,
                analyzed_threshold INTEGER,
                PRIMARY KEY (account_id, url)
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS account_puzzles (
                account_id TEXT NOT NULL,
                id TEXT NOT NULL,
                game_url TEXT NOT NULL,
                username TEXT NOT NULL,
                played_at INTEGER NOT NULL,
                white TEXT NOT NULL,
                black TEXT NOT NULL,
                result TEXT NOT NULL,
                move_number INTEGER NOT NULL,
                fen TEXT NOT NULL,
                side_to_move TEXT NOT NULL,
                best_move TEXT NOT NULL,
                solution TEXT NOT NULL,
                played_move TEXT NOT NULL,
                error_type TEXT,
                opponent_move TEXT,
                opponent_reply TEXT,
                category TEXT NOT NULL,
                best_score_cp INTEGER NOT NULL,
                played_score_cp INTEGER NOT NULL,
                regret_cp INTEGER NOT NULL,
                review_status TEXT NOT NULL DEFAULT 'new',
                solution_revealed INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (account_id, id),
                FOREIGN KEY (account_id) REFERENCES account_users(account_id) ON DELETE CASCADE,
                FOREIGN KEY (account_id, game_url)
                    REFERENCES account_games(account_id, url) ON DELETE CASCADE
            )
            """,
            f"""
            CREATE TABLE IF NOT EXISTS account_attempts (
                id {attempt_id_type},
                account_id TEXT NOT NULL,
                puzzle_id TEXT NOT NULL,
                attempted_at TEXT NOT NULL DEFAULT {attempted_at_default},
                move_uci TEXT NOT NULL,
                is_correct INTEGER NOT NULL,
                FOREIGN KEY (account_id, puzzle_id)
                    REFERENCES account_puzzles(account_id, id) ON DELETE CASCADE
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS user_settings (
                account_id TEXT NOT NULL REFERENCES account_users(account_id) ON DELETE CASCADE,
                key TEXT NOT NULL,
                value TEXT NOT NULL,
                PRIMARY KEY (account_id, key)
            )
            """,
            "CREATE INDEX IF NOT EXISTS account_puzzles_username_idx "
            "ON account_puzzles(account_id, username)",
            "CREATE INDEX IF NOT EXISTS account_attempts_puzzle_idx "
            "ON account_attempts(account_id, puzzle_id)",
            "CREATE INDEX IF NOT EXISTS account_puzzles_review_status_idx "
            "ON account_puzzles(account_id, username, review_status)",
        ]
        with self._transaction():
            if self.backend == "sqlite":
                self.connection.execute("PRAGMA foreign_keys = ON")
            for statement in statements:
                self._execute(statement)

        if self.backend == "sqlite":
            with self._transaction():
                column_rows = self._execute("PRAGMA table_info(puzzles)").fetchall()
            puzzle_columns = {row["name"] for row in column_rows}
        else:
            with self._transaction():
                column_rows = self._execute(
                    """
                    SELECT column_name AS name
                    FROM information_schema.columns
                    WHERE table_schema = current_schema() AND table_name = 'puzzles'
                    """
                ).fetchall()
            puzzle_columns = {row["name"] for row in column_rows}
        if "review_status" not in puzzle_columns:
            with self._transaction():
                self._execute(
                    "ALTER TABLE puzzles ADD COLUMN review_status TEXT NOT NULL DEFAULT 'new'"
                )
        if "opponent_move" not in puzzle_columns:
            with self._transaction():
                self._execute("ALTER TABLE puzzles ADD COLUMN opponent_move TEXT")
        if "opponent_reply" not in puzzle_columns:
            with self._transaction():
                self._execute("ALTER TABLE puzzles ADD COLUMN opponent_reply TEXT")
        if "error_type" not in puzzle_columns:
            with self._transaction():
                self._execute("ALTER TABLE puzzles ADD COLUMN error_type TEXT")
        if self.backend == "sqlite":
            with self._transaction():
                column_rows = self._execute("PRAGMA table_info(account_puzzles)").fetchall()
            account_puzzle_columns = {row["name"] for row in column_rows}
        else:
            with self._transaction():
                column_rows = self._execute(
                    """
                    SELECT column_name AS name
                    FROM information_schema.columns
                    WHERE table_schema = current_schema() AND table_name = 'account_puzzles'
                    """
                ).fetchall()
            account_puzzle_columns = {row["name"] for row in column_rows}
        if "opponent_move" not in account_puzzle_columns:
            with self._transaction():
                self._execute("ALTER TABLE account_puzzles ADD COLUMN opponent_move TEXT")
        if "opponent_reply" not in account_puzzle_columns:
            with self._transaction():
                self._execute("ALTER TABLE account_puzzles ADD COLUMN opponent_reply TEXT")
        if "error_type" not in account_puzzle_columns:
            with self._transaction():
                self._execute("ALTER TABLE account_puzzles ADD COLUMN error_type TEXT")
        if "solution_revealed" not in account_puzzle_columns:
            with self._transaction():
                self._execute(
                    "ALTER TABLE account_puzzles ADD COLUMN "
                    "solution_revealed INTEGER NOT NULL DEFAULT 0"
                )
        with self._transaction():
            self._execute(
                "CREATE INDEX IF NOT EXISTS puzzles_review_status_idx "
                "ON puzzles(username, review_status)"
            )

    def _register_account(self, email: str, display_name: str) -> None:
        account_key = (self._database_key, self.account_id)
        if self.backend == "postgres":
            with _POSTGRES_INITIALIZATION_LOCK:
                if account_key in _REGISTERED_POSTGRES_ACCOUNTS:
                    return
                self._upsert_account(email, display_name)
                _REGISTERED_POSTGRES_ACCOUNTS.add(account_key)
            return
        self._upsert_account(email, display_name)

    def _upsert_account(self, email: str, display_name: str) -> None:
        with self._transaction():
            self._execute(
                """
                INSERT INTO account_users (account_id, email, display_name)
                VALUES (?, ?, ?)
                ON CONFLICT(account_id) DO UPDATE SET
                    email = excluded.email,
                    display_name = excluded.display_name
                """,
                (self.account_id, email, display_name),
            )

    def close(self) -> None:
        self.connection.close()

    def __enter__(self) -> Store:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def get_setting(self, key: str, default: str = "") -> str:
        row = self._execute(
            "SELECT value FROM user_settings WHERE account_id = ? AND key = ?",
            (self.account_id, key),
        ).fetchone()
        return str(row["value"]) if row else default

    def set_setting(self, key: str, value: str) -> None:
        with self._transaction():
            self._execute(
                """
                INSERT INTO user_settings (account_id, key, value) VALUES (?, ?, ?)
                ON CONFLICT(account_id, key) DO UPDATE SET value = excluded.value
                WHERE user_settings.value != excluded.value
                """,
                (self.account_id, key, value),
            )

    def has_game(self, username: str, game_url: str) -> bool:
        row = self._execute(
            "SELECT 1 FROM account_games WHERE account_id = ? AND username = ? AND url = ?",
            (self.account_id, username.casefold(), game_url),
        ).fetchone()
        return row is not None

    def needs_analysis(
        self,
        game: GameRecord,
        username: str,
        engine: str,
        depth: int,
        threshold_cp: int,
    ) -> bool:
        row = self._execute(
            """
            SELECT pgn, analyzed_engine, analyzed_depth, analyzed_threshold
            FROM account_games WHERE account_id = ? AND url = ? AND username = ?
            """,
            (self.account_id, game.url, username.casefold()),
        ).fetchone()
        return (
            row is None
            or row["pgn"] != game.pgn
            or row["analyzed_engine"] != engine
            or row["analyzed_depth"] != depth
            or row["analyzed_threshold"] != threshold_cp
        )

    def save_game_analysis(
        self,
        game: GameRecord,
        username: str,
        engine: str,
        depth: int,
        threshold_cp: int,
        puzzles: list[Puzzle],
        overwrite_existing: bool = True,
    ) -> bool:
        username = username.casefold()
        conflict_clause = (
            """
            ON CONFLICT(account_id, url) DO UPDATE SET
                username = excluded.username, pgn = excluded.pgn,
                end_time = excluded.end_time, analyzed_engine = excluded.analyzed_engine,
                analyzed_depth = excluded.analyzed_depth,
                analyzed_threshold = excluded.analyzed_threshold
            """
            if overwrite_existing
            else "ON CONFLICT(account_id, url) DO NOTHING"
        )
        with self._transaction():
            cursor = self._execute(
                f"""
                INSERT INTO account_games (
                    account_id, url, username, pgn, end_time, analyzed_engine,
                    analyzed_depth, analyzed_threshold
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                {conflict_clause}
                """,
                (
                    self.account_id,
                    game.url,
                    username,
                    game.pgn,
                    game.end_time,
                    engine,
                    depth,
                    threshold_cp,
                ),
            )
            if not overwrite_existing and cursor.rowcount == 0:
                return False
            puzzle_ids = [puzzle.id for puzzle in puzzles]
            if puzzle_ids:
                placeholders = ",".join("?" for _ in puzzle_ids)
                self._execute(
                    f"DELETE FROM account_puzzles WHERE account_id = ? "
                    f"AND game_url = ? AND id NOT IN ({placeholders})",
                    (self.account_id, game.url, *puzzle_ids),
                )
            else:
                self._execute(
                    "DELETE FROM account_puzzles WHERE account_id = ? AND game_url = ?",
                    (self.account_id, game.url),
                )
            self._executemany(
                """
                INSERT INTO account_puzzles (
                    account_id, id, game_url, username, played_at, white, black,
                    result, move_number, fen, side_to_move, best_move, solution,
                    played_move, error_type, opponent_move, opponent_reply, category,
                    best_score_cp, played_score_cp, regret_cp
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(account_id, id) DO UPDATE SET
                    game_url = excluded.game_url, username = excluded.username,
                    played_at = excluded.played_at, white = excluded.white,
                    black = excluded.black, result = excluded.result,
                    move_number = excluded.move_number, fen = excluded.fen,
                    side_to_move = excluded.side_to_move, best_move = excluded.best_move,
                    solution = excluded.solution, played_move = excluded.played_move,
                    error_type = excluded.error_type,
                    opponent_move = excluded.opponent_move,
                    opponent_reply = excluded.opponent_reply,
                    category = excluded.category, best_score_cp = excluded.best_score_cp,
                    played_score_cp = excluded.played_score_cp, regret_cp = excluded.regret_cp
                """,
                [
                    (
                        self.account_id,
                        puzzle.id,
                        puzzle.game_url,
                        username,
                        puzzle.played_at,
                        puzzle.white,
                        puzzle.black,
                        puzzle.result,
                        puzzle.move_number,
                        puzzle.fen,
                        puzzle.side_to_move,
                        puzzle.best_move,
                        json.dumps(puzzle.solution),
                        puzzle.played_move,
                        puzzle.error_type,
                        puzzle.opponent_move,
                        puzzle.opponent_reply,
                        puzzle.category,
                        puzzle.best_score_cp,
                        puzzle.played_score_cp,
                        puzzle.regret_cp,
                    )
                    for puzzle in puzzles
                ],
            )
        return True

    def list_puzzles(self, username: str) -> list[dict[str, object]]:
        rows = self._execute(
            """
            SELECT p.*, COUNT(a.id) AS attempts,
                   SUM(CASE WHEN a.is_correct = 1 THEN 1 ELSE 0 END) AS correct_attempts
            FROM account_puzzles p
            LEFT JOIN account_attempts a
                ON a.account_id = p.account_id AND a.puzzle_id = p.id
            WHERE p.account_id = ? AND p.username = ?
            GROUP BY p.account_id, p.id
            ORDER BY CASE p.review_status
                        WHEN 'new' THEN 0
                        WHEN 'review_2' THEN 1
                        WHEN 'review_1' THEN 2
                        ELSE 3
                     END,
                     p.played_at DESC, p.move_number
            """,
            (self.account_id, username.casefold()),
        ).fetchall()
        return [dict(row) for row in rows]

    def mark_solution_revealed(self, puzzle_id: str) -> None:
        """Record that the account has revealed a puzzle's stored solution."""
        with self._transaction():
            row = self._execute(
                "SELECT 1 FROM account_puzzles WHERE account_id = ? AND id = ?",
                (self.account_id, puzzle_id),
            ).fetchone()
            if row is None:
                raise ValueError(f"Esercizio non trovato: {puzzle_id}")
            self._execute(
                "UPDATE account_puzzles SET solution_revealed = 1 "
                "WHERE account_id = ? AND id = ?",
                (self.account_id, puzzle_id),
            )

    def save_attempt(self, puzzle_id: str, move_uci: str, is_correct: bool) -> str:
        """Record an answer and return the updated spaced-review status."""
        with self._transaction():
            row = self._execute(
                "SELECT review_status FROM account_puzzles "
                "WHERE account_id = ? AND id = ?",
                (self.account_id, puzzle_id),
            ).fetchone()
            if row is None:
                raise ValueError(f"Esercizio non trovato: {puzzle_id}")
            current_status = str(row["review_status"])
            if current_status not in self.REVIEW_LABELS:
                raise ValueError(f"Stato di ripasso non valido: {current_status}")
            if not is_correct:
                next_status = "review_2"
            else:
                next_status = {
                    "new": "resolved",
                    "review_2": "review_1",
                    "review_1": "resolved",
                    "resolved": "resolved",
                }[current_status]
            self._execute(
                "INSERT INTO account_attempts "
                "(account_id, puzzle_id, move_uci, is_correct) VALUES (?, ?, ?, ?)",
                (self.account_id, puzzle_id, move_uci, int(is_correct)),
            )
            self._execute(
                "UPDATE account_puzzles SET review_status = ? "
                "WHERE account_id = ? AND id = ?",
                (next_status, self.account_id, puzzle_id),
            )
        return next_status

    def delete_user_data(self, username: str) -> None:
        with self._transaction():
            self._execute(
                "DELETE FROM account_games WHERE account_id = ? AND username = ?",
                (self.account_id, username.casefold()),
            )

    def analyzed_game_count(self, username: str) -> int:
        row = self._execute(
            "SELECT COUNT(*) AS count FROM account_games "
            "WHERE account_id = ? AND username = ? AND analyzed_engine IS NOT NULL",
            (self.account_id, username.casefold()),
        ).fetchone()
        return int(row["count"])
