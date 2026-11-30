"""Local SQLite storage for games, generated puzzles, and study attempts."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from .models import GameRecord, Puzzle


class Store:
    """Manage a local database; callers own the store context."""

    REVIEW_LABELS = {
        "new": "Da risolvere",
        "review_2": "Da rivedere 2",
        "review_1": "Da rivedere 1",
        "resolved": "Risolto",
    }

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(self.path)
        self.connection.row_factory = sqlite3.Row
        self._initialize()

    def _initialize(self) -> None:
        with self.connection:
            self.connection.executescript(
                """
                PRAGMA foreign_keys = ON;
                CREATE TABLE IF NOT EXISTS games (
                    url TEXT PRIMARY KEY,
                    username TEXT NOT NULL,
                    pgn TEXT NOT NULL,
                    end_time INTEGER NOT NULL,
                    analyzed_engine TEXT,
                    analyzed_depth INTEGER,
                    analyzed_threshold INTEGER
                );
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
                    category TEXT NOT NULL,
                    best_score_cp INTEGER NOT NULL,
                    played_score_cp INTEGER NOT NULL,
                    regret_cp INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS attempts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    puzzle_id TEXT NOT NULL REFERENCES puzzles(id) ON DELETE CASCADE,
                    attempted_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    move_uci TEXT NOT NULL,
                    is_correct INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS app_settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS puzzles_username_idx ON puzzles(username);
                CREATE INDEX IF NOT EXISTS attempts_puzzle_idx ON attempts(puzzle_id);
                """
            )
        puzzle_columns = {
            row["name"] for row in self.connection.execute("PRAGMA table_info(puzzles)")
        }
        if "review_status" not in puzzle_columns:
            with self.connection:
                self.connection.execute(
                    "ALTER TABLE puzzles ADD COLUMN review_status TEXT NOT NULL DEFAULT 'new'"
                )
        with self.connection:
            self.connection.execute(
                "CREATE INDEX IF NOT EXISTS puzzles_review_status_idx "
                "ON puzzles(username, review_status)"
            )

    def close(self) -> None:
        self.connection.close()

    def __enter__(self) -> Store:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def get_setting(self, key: str, default: str = "") -> str:
        row = self.connection.execute(
            "SELECT value FROM app_settings WHERE key = ?", (key,)
        ).fetchone()
        return str(row["value"]) if row else default

    def set_setting(self, key: str, value: str) -> None:
        with self.connection:
            self.connection.execute(
                """
                INSERT INTO app_settings (key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                WHERE app_settings.value != excluded.value
                """,
                (key, value),
            )

    def has_game(self, username: str, game_url: str) -> bool:
        row = self.connection.execute(
            "SELECT 1 FROM games WHERE username = ? AND url = ?",
            (username.casefold(), game_url),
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
        row = self.connection.execute(
            """
            SELECT pgn, analyzed_engine, analyzed_depth, analyzed_threshold
            FROM games WHERE url = ? AND username = ?
            """,
            (game.url, username.casefold()),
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
    ) -> None:
        username = username.casefold()
        with self.connection:
            self.connection.execute(
                """
                INSERT INTO games (url, username, pgn, end_time, analyzed_engine,
                                   analyzed_depth, analyzed_threshold)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(url) DO UPDATE SET
                    username = excluded.username, pgn = excluded.pgn,
                    end_time = excluded.end_time, analyzed_engine = excluded.analyzed_engine,
                    analyzed_depth = excluded.analyzed_depth,
                    analyzed_threshold = excluded.analyzed_threshold
                """,
                (game.url, username, game.pgn, game.end_time, engine, depth, threshold_cp),
            )
            puzzle_ids = [puzzle.id for puzzle in puzzles]
            if puzzle_ids:
                placeholders = ",".join("?" for _ in puzzle_ids)
                self.connection.execute(
                    f"DELETE FROM puzzles WHERE game_url = ? AND id NOT IN ({placeholders})",
                    (game.url, *puzzle_ids),
                )
            else:
                self.connection.execute("DELETE FROM puzzles WHERE game_url = ?", (game.url,))
            self.connection.executemany(
                """
                INSERT INTO puzzles (
                    id, game_url, username, played_at, white, black, result, move_number,
                    fen, side_to_move, best_move, solution, played_move, category,
                    best_score_cp, played_score_cp, regret_cp
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    game_url = excluded.game_url, username = excluded.username,
                    played_at = excluded.played_at, white = excluded.white,
                    black = excluded.black, result = excluded.result,
                    move_number = excluded.move_number, fen = excluded.fen,
                    side_to_move = excluded.side_to_move, best_move = excluded.best_move,
                    solution = excluded.solution, played_move = excluded.played_move,
                    category = excluded.category, best_score_cp = excluded.best_score_cp,
                    played_score_cp = excluded.played_score_cp, regret_cp = excluded.regret_cp
                """,
                [
                    (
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
                        puzzle.category,
                        puzzle.best_score_cp,
                        puzzle.played_score_cp,
                        puzzle.regret_cp,
                    )
                    for puzzle in puzzles
                ],
            )

    def list_puzzles(self, username: str) -> list[dict[str, object]]:
        rows = self.connection.execute(
            """
            SELECT p.*, COUNT(a.id) AS attempts,
                   SUM(CASE WHEN a.is_correct = 1 THEN 1 ELSE 0 END) AS correct_attempts
            FROM puzzles p LEFT JOIN attempts a ON a.puzzle_id = p.id
            WHERE p.username = ?
            GROUP BY p.id
            ORDER BY CASE p.review_status
                        WHEN 'new' THEN 0
                        WHEN 'review_2' THEN 1
                        WHEN 'review_1' THEN 2
                        ELSE 3
                     END,
                     p.played_at DESC, p.move_number
            """,
            (username.casefold(),),
        ).fetchall()
        return [dict(row) for row in rows]

    def save_attempt(self, puzzle_id: str, move_uci: str, is_correct: bool) -> str:
        """Record an answer and return the updated spaced-review status."""
        with self.connection:
            row = self.connection.execute(
                "SELECT review_status FROM puzzles WHERE id = ?", (puzzle_id,)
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
            self.connection.execute(
                "INSERT INTO attempts (puzzle_id, move_uci, is_correct) VALUES (?, ?, ?)",
                (puzzle_id, move_uci, int(is_correct)),
            )
            self.connection.execute(
                "UPDATE puzzles SET review_status = ? WHERE id = ?",
                (next_status, puzzle_id),
            )
        return next_status

    def delete_user_data(self, username: str) -> None:
        with self.connection:
            self.connection.execute(
                "DELETE FROM games WHERE username = ?", (username.casefold(),)
            )

    def analyzed_game_count(self, username: str) -> int:
        row = self.connection.execute(
            "SELECT COUNT(*) FROM games WHERE username = ? AND analyzed_engine IS NOT NULL",
            (username.casefold(),),
        ).fetchone()
        return int(row[0])
