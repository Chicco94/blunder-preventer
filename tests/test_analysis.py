from __future__ import annotations

import chess
import chess.engine

from blunder_preventer.analysis import (
    BLUNDER_THRESHOLD_CP,
    INACCURACY_THRESHOLD_CP,
    MISTAKE_THRESHOLD_CP,
    AnalysisError,
    analyze_game,
    analyze_games,
    classify_error_type,
    classify_mistake,
    find_stockfish_executable,
)
from blunder_preventer.models import GameRecord


class FakeEngine:
    def analyse(self, board: chess.Board, limit: chess.engine.Limit, multipv: int = 1):
        if board.fullmove_number == 1 and board.turn == chess.WHITE:
            return [
                {
                    "score": chess.engine.PovScore(chess.engine.Cp(500), chess.WHITE),
                    "pv": [
                        chess.Move.from_uci("d2d4"),
                        chess.Move.from_uci("d7d5"),
                    ],
                },
                {
                    "score": chess.engine.PovScore(chess.engine.Cp(150), chess.WHITE),
                    "pv": [chess.Move.from_uci("e2e4")],
                },
            ]
        return {"score": chess.engine.PovScore(chess.engine.Cp(0), chess.WHITE)}


def test_classifies_large_loss_and_missed_winning_position() -> None:
    assert classify_mistake(500, 0, 200) == "missed_win"
    assert classify_mistake(100, -200, 200) == "blunder"
    assert classify_mistake(300, 150, 200) is None


def test_classifies_inaccuracy_mistake_and_blunder_at_cp_boundaries() -> None:
    assert classify_mistake(500, 450, INACCURACY_THRESHOLD_CP) == "inaccuracy"
    assert classify_mistake(500, 401, INACCURACY_THRESHOLD_CP) == "inaccuracy"
    assert classify_mistake(500, 400, MISTAKE_THRESHOLD_CP) == "mistake"
    assert classify_mistake(500, 301, MISTAKE_THRESHOLD_CP) == "mistake"
    assert classify_mistake(500, 300, BLUNDER_THRESHOLD_CP) == "blunder"
    assert classify_mistake(500, 0, BLUNDER_THRESHOLD_CP) == "missed_win"


def test_import_threshold_can_filter_lower_severity_categories() -> None:
    assert classify_mistake(500, 450, MISTAKE_THRESHOLD_CP) is None
    assert classify_mistake(500, 400, BLUNDER_THRESHOLD_CP) is None


def test_error_type_prioritizes_opening_then_endgame() -> None:
    opening = chess.Board()
    assert (
        classify_error_type(
            opening,
            10,
            chess.Move.from_uci("e2e4"),
            chess.Move.from_uci("d2d4"),
            None,
        )
        == "opening"
    )

    endgame = chess.Board("8/8/8/8/8/2k5/8/K7 w - - 0 20")
    assert (
        classify_error_type(
            endgame,
            20,
            chess.Move.from_uci("a1b1"),
            chess.Move.from_uci("a1b1"),
            None,
        )
        == "endgame"
    )


def test_error_type_detects_tactical_and_positional_errors() -> None:
    tactical = chess.Board("3qk3/8/8/3p4/4P3/8/8/3QK3 w - - 0 20")
    assert (
        classify_error_type(
            tactical,
            20,
            chess.Move.from_uci("e4d5"),
            chess.Move.from_uci("e4e5"),
            None,
        )
        == "tactical"
    )

    tactical_reply = chess.Board("3qk3/8/8/3B4/4P3/8/8/3QK3 w - - 0 20")
    assert (
        classify_error_type(
            tactical_reply,
            20,
            chess.Move.from_uci("d1d2"),
            chess.Move.from_uci("e4e5"),
            chess.Move.from_uci("d8d5"),
        )
        == "tactical"
    )

    positional = chess.Board()
    assert (
        classify_error_type(
            positional,
            11,
            chess.Move.from_uci("d2d4"),
            chess.Move.from_uci("e2e4"),
            None,
        )
        == "positional"
    )


def test_analyze_game_creates_a_puzzle_for_the_user_move() -> None:
    game = GameRecord(
        url="https://www.chess.com/game/live/1",
        pgn='[White "Alice"]\n[Black "Bob"]\n[Result "1-0"]\n\n1. e4 e5 1-0',
        white="Alice",
        black="Bob",
        end_time=1_700_000_000,
        time_class="rapid",
        result="win",
    )

    puzzles = analyze_game(game, "alice", FakeEngine(), depth=10, threshold_cp=200)

    assert len(puzzles) == 1
    puzzle = puzzles[0]
    assert puzzle.move_number == 1
    assert puzzle.side_to_move == "white"
    assert puzzle.best_move == "d2d4"
    assert puzzle.played_move == "e2e4"
    assert puzzle.category == "missed_win"
    assert puzzle.solution[0] == "d4"
    assert puzzle.opponent_move is None
    assert puzzle.opponent_reply == "e7e5"
    assert puzzle.error_type == "opening"


def test_analyze_game_records_the_opponents_previous_move() -> None:
    class LaterBlunderEngine(FakeEngine):
        def analyse(self, board: chess.Board, limit: chess.engine.Limit, multipv: int = 1):
            if board.fullmove_number == 2 and board.turn == chess.WHITE and multipv == 2:
                return [
                    {
                        "score": chess.engine.PovScore(chess.engine.Cp(500), chess.WHITE),
                        "pv": [chess.Move.from_uci("g1f3"), chess.Move.from_uci("g8f6")],
                    },
                    {
                        "score": chess.engine.PovScore(chess.engine.Cp(100), chess.WHITE),
                        "pv": [chess.Move.from_uci("d2d4")],
                    },
                ]
            return super().analyse(board, limit, multipv)

    game = GameRecord(
        url="game-with-opponent-move",
        pgn='[White "Alice"]\n[Black "Bob"]\n[Result "*"]\n\n1. e4 e5 2. Nf3 Nc6 *',
        white="Alice",
        black="Bob",
        end_time=1,
        time_class="rapid",
        result="*",
    )

    puzzles = analyze_game(game, "alice", LaterBlunderEngine(), depth=10, threshold_cp=200)

    assert len(puzzles) == 2
    assert puzzles[1].move_number == 2
    assert puzzles[1].opponent_move == "e7e5"
    assert puzzles[1].opponent_reply == "b8c6"


def test_analyze_game_ignores_close_alternative_moves() -> None:
    class AmbiguousEngine(FakeEngine):
        def analyse(self, board: chess.Board, limit: chess.engine.Limit, multipv: int = 1):
            result = super().analyse(board, limit, multipv)
            if board.fullmove_number == 1 and board.turn == chess.WHITE:
                result[1]["score"] = chess.engine.PovScore(chess.engine.Cp(480), chess.WHITE)
            return result

    game = GameRecord(
        url="game",
        pgn='[White "Alice"]\n[Black "Bob"]\n\n1. e4 e5 *',
        white="Alice",
        black="Bob",
        end_time=1,
        time_class="rapid",
        result="*",
    )
    assert analyze_game(game, "Alice", AmbiguousEngine(), 10, 200) == []


def test_analyze_game_rejects_unsupported_variants() -> None:
    game = GameRecord(
        url="game",
        pgn='[White "Alice"]\n[Black "Bob"]\n[Variant "Chess960"]\n\n1. e4 *',
        white="Alice",
        black="Bob",
        end_time=1,
        time_class="rapid",
        result="*",
    )
    try:
        analyze_game(game, "Alice", FakeEngine(), 10, 200)
    except AnalysisError as exc:
        assert "variante non supportata" in str(exc)
    else:
        raise AssertionError("Expected unsupported variant to fail")


def test_analyze_games_does_not_start_engine_for_empty_game_list() -> None:
    assert analyze_games([], "Alice", "missing-stockfish", 10, 200) == []


def test_find_stockfish_uses_explicit_environment_path(tmp_path, monkeypatch) -> None:
    engine_path = tmp_path / "stockfish"
    engine_path.write_text("test engine")
    monkeypatch.setenv("STOCKFISH_PATH", str(engine_path))

    assert find_stockfish_executable() == engine_path.resolve()


def test_find_stockfish_falls_back_to_system_path(tmp_path, monkeypatch) -> None:
    engine_path = tmp_path / "stockfish"
    engine_path.write_text("test engine")
    monkeypatch.delenv("STOCKFISH_PATH", raising=False)
    monkeypatch.setattr("blunder_preventer.analysis.shutil.which", lambda _: str(engine_path))

    assert find_stockfish_executable() == engine_path.resolve()


def test_invalid_explicit_stockfish_path_is_not_silently_ignored(monkeypatch) -> None:
    monkeypatch.setenv("STOCKFISH_PATH", "missing-stockfish")
    monkeypatch.setattr(
        "blunder_preventer.analysis.shutil.which",
        lambda _: "system-stockfish",
    )

    assert find_stockfish_executable() is None
