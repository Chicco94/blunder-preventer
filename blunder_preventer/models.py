"""Typed data structures shared by the application services."""

from dataclasses import dataclass


@dataclass(frozen=True)
class GameRecord:
    url: str
    pgn: str
    white: str
    black: str
    end_time: int
    time_class: str
    result: str


@dataclass(frozen=True)
class Puzzle:
    id: str
    game_url: str
    username: str
    played_at: int
    white: str
    black: str
    result: str
    move_number: int
    fen: str
    side_to_move: str
    best_move: str
    solution: tuple[str, ...]
    played_move: str
    category: str
    best_score_cp: int
    played_score_cp: int
    regret_cp: int
    error_type: str | None = None
    opponent_move: str | None = None
    opponent_reply: str | None = None


@dataclass(frozen=True)
class AnalysisSummary:
    games_imported: int
    games_analyzed: int
    puzzles_created: int
    puzzles: tuple[Puzzle, ...]
