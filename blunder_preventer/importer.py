"""Shared orchestration for fetching and analyzing recent Chess.com games."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .analysis import AnalysisError, analyze_games
from .chesscom import fetch_recent_games
from .models import GameRecord, Puzzle
from .storage import Store


@dataclass(frozen=True)
class ImportResult:
    games_found: int
    games_already_imported: int
    games_selected: int
    games_analyzed: int
    puzzles_created: int
    total_puzzles: int


def games_to_import(
    store: Store,
    username: str,
    games: list[GameRecord],
    force_import: bool,
) -> list[GameRecord]:
    if force_import:
        return games
    return [game for game in games if not store.has_game(username, game.url)]


def import_recent_games(
    store: Store,
    username: str,
    engine_path: str,
    game_count: int = 10,
    depth: int = 14,
    threshold_cp: int = 200,
    force_import: bool = False,
    progress: Callable[[str], None] | None = None,
) -> ImportResult:
    def report(message: str) -> None:
        if progress is not None:
            progress(message)

    games = fetch_recent_games(username, game_count)
    report(f"Trovate {len(games)} partite pubbliche.")
    already_imported = [game for game in games if store.has_game(username, game.url)]
    selected_games = games_to_import(store, username, games, force_import)
    if not selected_games:
        return ImportResult(len(games), len(already_imported), 0, 0, 0, 0)

    engine_file = Path(engine_path).expanduser().resolve()
    if not engine_file.is_file():
        raise AnalysisError("L'eseguibile Stockfish rilevato non è più disponibile.")
    engine_signature = f"{engine_file}:{engine_file.stat().st_mtime_ns}"
    pending_games = (
        selected_games
        if force_import
        else [
            game
            for game in selected_games
            if store.needs_analysis(game, username, engine_signature, depth, threshold_cp)
        ]
    )
    def report_analysis_progress(_done: int, _total: int, message: str) -> None:
        report(f"{message} ({_done}/{_total})")

    puzzles = analyze_games(
        pending_games,
        username,
        str(engine_file),
        depth,
        threshold_cp,
        progress=report_analysis_progress,
    )
    puzzles_by_game: dict[str, list[Puzzle]] = {}
    for puzzle in puzzles:
        puzzles_by_game.setdefault(puzzle.game_url, []).append(puzzle)
    puzzles_created = 0
    for game in pending_games:
        game_puzzles = puzzles_by_game.get(game.url, [])
        saved = store.save_game_analysis(
            game,
            username,
            engine_signature,
            depth,
            threshold_cp,
            game_puzzles,
            overwrite_existing=force_import,
        )
        if saved:
            puzzles_created += len(game_puzzles)

    return ImportResult(
        games_found=len(games),
        games_already_imported=len(already_imported),
        games_selected=len(selected_games),
        games_analyzed=len(pending_games),
        puzzles_created=puzzles_created,
        total_puzzles=len(store.list_puzzles(username)),
    )
