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
