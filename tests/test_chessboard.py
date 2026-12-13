from __future__ import annotations

import chess
import pytest

from blunder_preventer.chessboard import build_board_data, resolve_drag_move


def test_board_data_includes_piece_art_and_only_legal_moves() -> None:
    data = build_board_data(chess.STARTING_FEN)

    assert len(data["squares"]) == 64
    assert data["squares"][0]["name"] == "a8"
    assert data["squares"][0]["piece"] == "bR"
    assert data["piece_images"]["bR"].startswith("data:image/svg+xml;base64,")
    assert data["move_arrow"] is None
    assert data["feedback"] is None
    assert {"from": "e2", "to": "e4", "promotion": None} in data["legal_moves"]
    assert not any(
        move["from"] == "e2" and move["to"] == "e5" for move in data["legal_moves"]
    )


def test_black_to_move_sees_its_pieces_at_the_bottom() -> None:
    board = chess.Board()
    board.push_san("e4")
    data = build_board_data(board.fen())

    assert data["squares"][0]["name"] == "h1"
    assert data["squares"][0]["piece"] == "wR"
    assert data["squares"][56]["name"] == "h8"
    assert data["squares"][56]["piece"] == "bR"


def test_board_data_includes_played_move_arrow_when_enabled() -> None:
    data = build_board_data(
        chess.STARTING_FEN, move_arrow=chess.Move.from_uci("e2e4")
    )

    assert data["move_arrow"] == {"from": "e2", "to": "e4"}


def test_board_data_includes_opponents_previous_move_arrow() -> None:
    board = chess.Board()
    board.push_san("e4")
    data = build_board_data(
        board.fen(),
        opponent_move_arrow=chess.Move.from_uci("e7e5"),
    )

    assert data["opponent_move_arrow"] == {"from": "e7", "to": "e5"}
    assert data["move_arrow"] is None


def test_board_data_includes_opponents_next_move_arrow() -> None:
    data = build_board_data(
        chess.STARTING_FEN,
        opponent_reply_arrow=chess.Move.from_uci("e7e5"),
    )

    assert data["opponent_reply_arrow"] == {"from": "e7", "to": "e5"}
    assert data["opponent_move_arrow"] is None


def test_board_data_includes_user_arrows_and_toggle_state() -> None:
    data = build_board_data(
        chess.STARTING_FEN,
        user_arrows=[{"from": "e2", "to": "e4"}],
        user_arrows_enabled=False,
    )

    assert data["user_arrows"] == [{"from": "e2", "to": "e4"}]
    assert data["user_arrows_enabled"] is False


@pytest.mark.parametrize(
    "arrows",
    [
        [{"from": "z9", "to": "e4"}],
        [{"from": "e2", "to": "e2"}],
        [{"from": 12, "to": "e4"}],
    ],
)
def test_board_data_rejects_invalid_user_arrows(arrows: list[dict[str, object]]) -> None:
    with pytest.raises(ValueError, match="freccia personalizzata"):
        build_board_data(chess.STARTING_FEN, user_arrows=arrows)


def test_board_data_prepares_four_solution_positions() -> None:
    moves = [
        chess.Move.from_uci(move)
        for move in ("e2e4", "e7e5", "g1f3", "b8c6")
    ]

    data = build_board_data(
        chess.STARTING_FEN,
        solution_moves=moves,
        solution_active=True,
    )

    square_indexes = {
        str(square["name"]): index for index, square in enumerate(data["squares"])
    }
    positions = data["solution_positions"]
    assert data["solution_moves"] == ["e4", "e5", "Nf3", "Nc6"]
    assert len(positions) == 5
    assert positions[0][square_indexes["e2"]] == "wP"
    assert positions[1][square_indexes["e2"]] is None
    assert positions[1][square_indexes["e4"]] == "wP"
    assert positions[2][square_indexes["e7"]] is None
    assert positions[2][square_indexes["e5"]] == "bP"
    assert positions[4][square_indexes["c6"]] == "bN"
    assert len(data["motif_positions"]) == 5


def test_board_data_analyzes_motifs_for_each_solution_position() -> None:
    data = build_board_data(
        "4k3/4r3/8/8/8/8/8/K3R3 w - - 0 1",
        board_id="puzzle-1",
        solution_moves=[chess.Move.from_uci("a1a2")],
        solution_active=True,
    )

    assert data["board_id"] == "puzzle-1"
    motif_positions = data["motif_positions"]
    assert len(motif_positions) == 2
    assert any(mark["kind"] == "pin" for mark in motif_positions[0]["marks"])
    assert any(mark["kind"] == "pin" for mark in motif_positions[1]["marks"])


def test_board_data_rejects_illegal_solution_line() -> None:
    with pytest.raises(ValueError, match="mossa non legale"):
        build_board_data(
            chess.STARTING_FEN,
            solution_moves=[chess.Move.from_uci("e2e5")],
            solution_active=True,
        )


def test_board_data_orients_played_move_arrow_with_black_at_the_bottom() -> None:
    board = chess.Board()
    board.push_san("e4")
    data = build_board_data(board.fen(), move_arrow=chess.Move.from_uci("e7e5"))

    assert data["move_arrow"] == {"from": "e7", "to": "e5"}
    assert data["squares"][51]["name"] == "e7"
    assert data["squares"][35]["name"] == "e5"


def test_board_data_rejects_illegal_played_move_arrow() -> None:
    with pytest.raises(ValueError, match="non è legale"):
        build_board_data(chess.STARTING_FEN, move_arrow=chess.Move.from_uci("e2e5"))


@pytest.mark.parametrize("feedback", ["success", "error", "warning"])
def test_board_data_includes_feedback_icon(feedback: str) -> None:
    assert build_board_data(chess.STARTING_FEN, feedback=feedback)["feedback"] == feedback


def test_board_data_rejects_unknown_feedback_icon() -> None:
    with pytest.raises(ValueError, match="feedback"):
        build_board_data(chess.STARTING_FEN, feedback="unknown")


def test_drag_move_is_validated_against_the_position() -> None:
    move = resolve_drag_move(
        chess.STARTING_FEN, {"from": "e2", "to": "e4", "promotion": None}
    )
    assert move == chess.Move.from_uci("e2e4")

    with pytest.raises(ValueError, match="non è legale"):
        resolve_drag_move(
            chess.STARTING_FEN, {"from": "e2", "to": "e5", "promotion": None}
        )


def test_drag_move_defaults_to_queen_for_promotion() -> None:
    fen = "8/P7/8/8/8/8/8/k6K w - - 0 1"
    move = resolve_drag_move(
        fen, {"from": "a7", "to": "a8", "promotion": "n"}
    )

    assert move == chess.Move.from_uci("a7a8n")


def test_promotion_choices_are_present_in_board_data() -> None:
    fen = "8/P7/8/8/8/8/8/k6K w - - 0 1"
    data = build_board_data(fen)

    promotions = {
        move["promotion"]
        for move in data["legal_moves"]
        if move["from"] == "a7" and move["to"] == "a8"
    }
    assert promotions == {"q", "r", "b", "n"}
    assert all(
        data["piece_images"][f"w{piece}"].startswith("data:image/svg+xml;base64,")
        for piece in ("Q", "R", "B", "N")
    )


@pytest.mark.parametrize(
    "move_data",
    [
        None,
        {"from": "e2"},
        {"from": "e2", "to": "e4", "promotion": "king"},
        {"from": "z9", "to": "e4", "promotion": None},
    ],
)
def test_drag_move_rejects_malformed_input(move_data: object) -> None:
    with pytest.raises(ValueError):
        resolve_drag_move(chess.STARTING_FEN, move_data)
