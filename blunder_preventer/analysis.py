"""Analyze completed games and extract instructive positions with a UCI engine."""

from __future__ import annotations

import hashlib
import io
import os
import shutil
from collections.abc import Callable
from pathlib import Path

import chess
import chess.engine
import chess.pgn

from .models import GameRecord, Puzzle

WINNING_SCORE_CP = 300
SCORE_RANGE = 10_000
AMBIGUOUS_MOVE_GAP_CP = 50
INACCURACY_THRESHOLD_CP = 50
MISTAKE_THRESHOLD_CP = 100
BLUNDER_THRESHOLD_CP = 200
OPENING_LAST_MOVE = 10
ENDGAME_MAX_NON_PAWN_MATERIAL_CP = 2600
PIECE_MATERIAL_CP = {
    chess.KNIGHT: 300,
    chess.BISHOP: 300,
    chess.ROOK: 500,
    chess.QUEEN: 900,
}


def find_stockfish_executable() -> Path | None:
    """Find Stockfish from configuration, PATH, or the local engine folder."""
    configured_path = os.environ.get("STOCKFISH_PATH", "").strip()
    if configured_path:
        candidate = Path(configured_path).expanduser()
        return candidate.resolve() if candidate.is_file() else None

    on_path = shutil.which("stockfish")
    if on_path:
        return Path(on_path).resolve()

    project_root = Path(__file__).resolve().parents[1]
    candidates = [
        Path("/usr/games/stockfish"),
        Path("/usr/bin/stockfish"),
        project_root / "stockfish" / "stockfish-windows-x86-64-universal.exe",
        project_root / "stockfish" / "stockfish",
    ]
    return next(
        (candidate.resolve() for candidate in candidates if candidate.is_file()),
        None,
    )


class AnalysisError(RuntimeError):
    """Raised when a game cannot be analyzed reliably."""


def _score_cp(score: chess.engine.Score | None) -> int:
    if score is None:
        return 0
    return score.score(mate_score=SCORE_RANGE) or 0


def classify_mistake(best_score_cp: int, played_score_cp: int, threshold_cp: int) -> str | None:
    """Classify an evaluation loss from the mover's view if it meets the import threshold."""
    regret = best_score_cp - played_score_cp
    if regret < threshold_cp:
        return None
    if best_score_cp >= WINNING_SCORE_CP and played_score_cp < WINNING_SCORE_CP:
        return "missed_win"
    if regret >= BLUNDER_THRESHOLD_CP:
        return "blunder"
    if regret >= MISTAKE_THRESHOLD_CP:
        return "mistake"
    if regret >= INACCURACY_THRESHOLD_CP:
        return "inaccuracy"
    return None


def _is_forcing_tactical_move(board: chess.Board, move: chess.Move) -> bool:
    return move in board.legal_moves and (
        board.is_capture(move) or board.gives_check(move) or move.promotion is not None
    )


def classify_error_type(
    board: chess.Board,
    move_number: int,
    best_move: chess.Move,
    played_move: chess.Move,
    opponent_reply: chess.Move | None,
) -> str:
    """Classify an error by game phase, then by immediate forcing tactics."""
    if move_number <= OPENING_LAST_MOVE:
        return "opening"

    non_pawn_material = sum(
        len(board.pieces(piece_type, color)) * PIECE_MATERIAL_CP[piece_type]
        for color in chess.COLORS
        for piece_type in PIECE_MATERIAL_CP
    )
    if not board.queens and non_pawn_material <= ENDGAME_MAX_NON_PAWN_MATERIAL_CP:
        return "endgame"

    if _is_forcing_tactical_move(board, best_move):
        return "tactical"

    played_position = board.copy()
    played_position.push(played_move)
    if opponent_reply and _is_forcing_tactical_move(played_position, opponent_reply):
        return "tactical"

    return "positional"


def _puzzle_id(game_url: str, fen: str, best_move: str) -> str:
    value = f"{game_url}\0{fen}\0{best_move}"
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def analyze_game(
    game: GameRecord,
    username: str,
    engine: chess.engine.SimpleEngine,
    depth: int,
    threshold_cp: int,
) -> list[Puzzle]:
    """Analyze the moves played by ``username`` and return qualifying exercises."""
    try:
        parsed = chess.pgn.read_game(io.StringIO(game.pgn))
    except (ValueError, UnicodeError) as exc:
        raise AnalysisError(f"PGN non valido per la partita {game.url}.") from exc
    if parsed is None or parsed.errors:
        detail = str(parsed.errors[0]) if parsed and parsed.errors else "PGN vuoto"
        raise AnalysisError(f"Impossibile leggere la partita {game.url}: {detail}")
    variant = parsed.headers.get("Variant", "Standard").casefold()
    if variant not in {"standard", "chess", "normal"}:
        raise AnalysisError(f"La partita {game.url} usa una variante non supportata: {variant}.")

    username_key = username.casefold()
    if parsed.headers.get("White", "").casefold() == username_key:
        player_color = chess.WHITE
    elif parsed.headers.get("Black", "").casefold() == username_key:
        player_color = chess.BLACK
    else:
        raise AnalysisError(f"La partita {game.url} non appartiene a {username}.")

    board = parsed.board()
    mainline_moves = list(parsed.mainline_moves())
    puzzles: list[Puzzle] = []
    for move_index, move in enumerate(mainline_moves):
        if board.turn == player_color:
            before_fen = board.fen()
            move_number = board.fullmove_number
            opponent_move = board.peek() if board.move_stack else None
            opponent_reply = (
                mainline_moves[move_index + 1]
                if move_index + 1 < len(mainline_moves)
                else None
            )
            best_infos = engine.analyse(board, chess.engine.Limit(depth=depth), multipv=2)
            if isinstance(best_infos, dict):
                best_infos = [best_infos]
            if not best_infos:
                raise AnalysisError(f"Il motore non ha prodotto linee per la partita {game.url}.")
            best_info = best_infos[0]
            best_pv = best_info.get("pv", [])
            if not best_pv:
                board.push(move)
                continue
            best_move = best_pv[0]
            best_score = best_info["score"].pov(player_color)
            second_score_cp = (
                _score_cp(best_infos[1]["score"].pov(player_color))
                if len(best_infos) > 1
                else None
            )
            board.push(move)
            played_info = engine.analyse(board, chess.engine.Limit(depth=depth))
            played_pv = played_info.get("pv", [])
            played_score = played_info["score"].pov(player_color)
            best_score_cp = _score_cp(best_score)
            played_score_cp = _score_cp(played_score)
            category = classify_mistake(best_score_cp, played_score_cp, threshold_cp)
            if category and (
                second_score_cp is None
                or best_score_cp - second_score_cp >= AMBIGUOUS_MOVE_GAP_CP
            ):
                solution_board = chess.Board(before_fen)
                solution: list[str] = []
                for solution_move in best_pv:
                    if (
                        solution_board.is_game_over()
                        or solution_move not in solution_board.legal_moves
                    ):
                        break
                    solution.append(solution_board.san(solution_move))
                    solution_board.push(solution_move)
                if solution:
                    puzzles.append(
                        Puzzle(
                            id=_puzzle_id(game.url, before_fen, best_move.uci()),
                            game_url=game.url,
                            username=username,
                            played_at=game.end_time,
                            white=game.white,
                            black=game.black,
                            result=parsed.headers.get("Result", game.result),
                            move_number=move_number,
                            fen=before_fen,
                            side_to_move="white" if player_color else "black",
                            best_move=best_move.uci(),
                            solution=tuple(solution),
                            played_move=move.uci(),
                            category=category,
                            best_score_cp=best_score_cp,
                            played_score_cp=played_score_cp,
                            regret_cp=best_score_cp - played_score_cp,
                            error_type=classify_error_type(
                                chess.Board(before_fen),
                                move_number,
                                best_move,
                                move,
                                played_pv[0] if played_pv else None,
                            ),
                            opponent_move=(
                                opponent_move.uci() if opponent_move is not None else None
                            ),
                            opponent_reply=(
                                opponent_reply.uci() if opponent_reply is not None else None
                            ),
                        )
                    )
        else:
            board.push(move)
    return puzzles


def analyze_games(
    games: list[GameRecord],
    username: str,
    engine_path: str,
    depth: int,
    threshold_cp: int,
    progress: Callable[[int, int, str], None] | None = None,
) -> list[Puzzle]:
    """Analyze a set of games using a locally installed UCI engine executable."""
    if not games:
        return []
    try:
        engine = chess.engine.SimpleEngine.popen_uci(engine_path)
    except (OSError, chess.engine.EngineError) as exc:
        raise AnalysisError(
            "Non riesco ad avviare Stockfish. Verifica l'installazione del motore."
        ) from exc
    puzzles: list[Puzzle] = []
    try:
        for index, game in enumerate(games, start=1):
            if progress:
                progress(index - 1, len(games), f"Analisi partita {index}/{len(games)}")
            puzzles.extend(analyze_game(game, username, engine, depth, threshold_cp))
        if progress:
            progress(len(games), len(games), "Analisi completata")
    except chess.engine.EngineError as exc:
        raise AnalysisError(f"Il motore Stockfish ha interrotto l'analisi: {exc}") from exc
    finally:
        engine.quit()
    return puzzles
