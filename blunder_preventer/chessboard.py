"""Interactive, drag-and-drop chessboard built with a Streamlit v2 component."""

from __future__ import annotations

import base64
from functools import lru_cache
from pathlib import Path

import chess
import streamlit.components.v2 as components

_PIECE_ASSET_DIR = Path(__file__).parent / "assets" / "chessnut"
PIECE_IMAGES = {
    f"{color}{piece}": (
        "data:image/svg+xml;base64,"
        + base64.b64encode(
            (_PIECE_ASSET_DIR / f"{color}{piece}.svg").read_bytes()
        ).decode("ascii")
    )
    for color in ("w", "b")
    for piece in ("K", "Q", "R", "B", "N", "P")
}

_HTML = '<div class="bp-board" role="grid" aria-label="Scacchiera"></div>'

@lru_cache(maxsize=1)
def _chessboard_component():
    return components.component(
        "blunder-preventer.chessboard",
        html=_HTML,
        css="chessboard.css",
        js="chessboard.js",
    )


def build_board_data(
    fen: str,
    *,
    board_id: str = "board",
    move_arrow: chess.Move | None = None,
    opponent_move_arrow: chess.Move | None = None,
    opponent_reply_arrow: chess.Move | None = None,
    user_arrows: object = None,
    user_arrows_enabled: bool = True,
    solution_moves: list[chess.Move] | None = None,
    solution_active: bool = False,
    feedback: str | None = None,
) -> dict[str, object]:
    """Create a display and legal-move payload from a chess position."""
    board = chess.Board(fen)
    if move_arrow is not None and move_arrow not in board.legal_moves:
        raise ValueError("La mossa da mostrare sulla scacchiera non è legale.")
    if feedback not in {None, "success", "error", "warning"}:
        raise ValueError("Tipo di feedback sulla scacchiera non valido.")
    serialized_user_arrows: list[dict[str, str]] = []
    if user_arrows is not None and not isinstance(user_arrows, list):
        raise ValueError("Le frecce personalizzate non sono valide.")
    for arrow in user_arrows or []:
        if not isinstance(arrow, dict):
            raise ValueError("Una freccia personalizzata non è valida.")
        from_square = arrow.get("from")
        to_square = arrow.get("to")
        if (
            not isinstance(from_square, str)
            or not isinstance(to_square, str)
            or from_square not in chess.SQUARE_NAMES
            or to_square not in chess.SQUARE_NAMES
            or from_square == to_square
        ):
            raise ValueError("Una freccia personalizzata non è valida.")
        serialized_user_arrows.append({"from": from_square, "to": to_square})
    ranks = range(7, -1, -1) if board.turn == chess.WHITE else range(8)
    files = range(8) if board.turn == chess.WHITE else range(7, -1, -1)
    squares: list[dict[str, object]] = []
    for rank in ranks:
        for file_index in files:
            square_index = chess.square(file_index, rank)
            piece = board.piece_at(square_index)
            piece_data = None
            if piece:
                piece_data = f"{'w' if piece.color else 'b'}{piece.symbol().upper()}"
            squares.append(
                {
                    "name": chess.square_name(square_index),
                    "light": (file_index + rank) % 2 == 1,
                    "piece": piece_data,
                    "label": (
                        f"{chess.square_name(square_index)}, {piece.symbol()}"
                        if piece
                        else chess.square_name(square_index)
                    ),
                }
            )

    legal_moves = [
        {
            "from": chess.square_name(move.from_square),
            "to": chess.square_name(move.to_square),
            "promotion": chess.piece_symbol(move.promotion) if move.promotion else None,
        }
        for move in board.legal_moves
    ]
    serialized_solution_moves: list[str] = []
    solution_board = board.copy()
    if solution_active and not solution_moves:
        raise ValueError("Non ci sono mosse disponibili da mostrare.")
    for move in solution_moves or []:
        if move not in solution_board.legal_moves:
            raise ValueError("La linea della soluzione contiene una mossa non legale.")
        serialized_solution_moves.append(solution_board.san(move))
        solution_board.push(move)
    return {
        "board_id": board_id,
        "fen": board.fen(),
        "squares": squares,
        "legal_moves": legal_moves,
        "move_arrow": (
            {
                "from": chess.square_name(move_arrow.from_square),
                "to": chess.square_name(move_arrow.to_square),
            }
            if move_arrow is not None
            else None
        ),
        "opponent_move_arrow": (
            {
                "from": chess.square_name(opponent_move_arrow.from_square),
                "to": chess.square_name(opponent_move_arrow.to_square),
            }
            if opponent_move_arrow is not None
            else None
        ),
        "opponent_reply_arrow": (
            {
                "from": chess.square_name(opponent_reply_arrow.from_square),
                "to": chess.square_name(opponent_reply_arrow.to_square),
            }
            if opponent_reply_arrow is not None
            else None
        ),
        "user_arrows": serialized_user_arrows,
        "user_arrows_enabled": user_arrows_enabled,
        "solution_active": solution_active,
        "solution_moves": serialized_solution_moves,
        "feedback": feedback,
        "piece_images": PIECE_IMAGES,
        "turn": "white" if board.turn else "black",
    }


def resolve_drag_move(fen: str, move_data: object) -> chess.Move:
    """Validate a drag-and-drop move against the puzzle position."""
    if not isinstance(move_data, dict):
        raise ValueError("Trascina un pezzo su una casella evidenziata.")
    from_square = move_data.get("from")
    to_square = move_data.get("to")
    promotion = move_data.get("promotion")
    if not isinstance(from_square, str) or not isinstance(to_square, str):
        raise ValueError("La mossa trascinata non è valida.")
    if promotion is not None and promotion not in {"q", "r", "b", "n"}:
        raise ValueError("Promozione non valida.")
    uci = f"{from_square}{to_square}{promotion or ''}"
    try:
        move = chess.Move.from_uci(uci)
        board = chess.Board(fen)
    except ValueError as exc:
        raise ValueError("La mossa trascinata non è valida.") from exc
    if move not in board.legal_moves:
        raise ValueError("La mossa non è legale in questa posizione.")
    return move


def render_chessboard(
    fen: str,
    *,
    key: str,
    move_arrow: chess.Move | None = None,
    opponent_move_arrow: chess.Move | None = None,
    opponent_reply_arrow: chess.Move | None = None,
    user_arrows: object = None,
    user_arrows_enabled: bool = True,
    solution_moves: list[chess.Move] | None = None,
    solution_active: bool = False,
    feedback: str | None = None,
):
    """Mount the interactive board and return its latest move event."""
    return _chessboard_component()(
        data=build_board_data(
            fen,
            board_id=key,
            move_arrow=move_arrow,
            opponent_move_arrow=opponent_move_arrow,
            opponent_reply_arrow=opponent_reply_arrow,
            user_arrows=user_arrows,
            user_arrows_enabled=user_arrows_enabled,
            solution_moves=solution_moves,
            solution_active=solution_active,
            feedback=feedback,
        ),
        default={"move": None},
        key=key,
        on_move_change=lambda: None,
        width="stretch",
        height=690 if solution_active else 630,
    )
