"""Heuristic detection of tactical motifs for study-board annotations."""

from __future__ import annotations

import chess

_PIECE_NAMES = {
    chess.PAWN: "pedone",
    chess.KNIGHT: "cavallo",
    chess.BISHOP: "alfiere",
    chess.ROOK: "torre",
    chess.QUEEN: "donna",
    chess.KING: "re",
}
_FORK_TARGETS = {chess.KING, chess.QUEEN, chess.ROOK}
_VALUABLE_PIECES = {chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN}


def _piece_name(piece: chess.Piece, square: chess.Square) -> str:
    color = "bianco" if piece.color == chess.WHITE else "nero"
    return f"{_PIECE_NAMES[piece.piece_type]} {color} in {chess.square_name(square)}"


def analyze_position_motifs(board: chess.Board) -> dict[str, list[dict[str, str]] | list[str]]:
    """Return heuristic motif marks, explanatory arrows, and short descriptions."""
    marks: list[dict[str, str]] = []
    arrows: list[dict[str, str]] = []
    summaries: list[str] = []
    seen_marks: set[tuple[str, str]] = set()
    seen_arrows: set[tuple[str, str, str]] = set()
    seen_summaries: set[str] = set()

    def add_mark(square: chess.Square, kind: str, label: str) -> None:
        key = (chess.square_name(square), kind)
        if key not in seen_marks:
            marks.append({"square": key[0], "kind": key[1], "label": label})
            seen_marks.add(key)
        if label not in seen_summaries:
            summaries.append(label)
            seen_summaries.add(label)

    def add_arrow(source: chess.Square, target: chess.Square, kind: str) -> None:
        key = (chess.square_name(source), chess.square_name(target), kind)
        if key not in seen_arrows:
            arrows.append({"from": key[0], "to": key[1], "kind": kind})
            seen_arrows.add(key)

    for square, piece in board.piece_map().items():
        if piece.piece_type != chess.KING and board.is_pinned(piece.color, square):
            add_mark(
                square,
                "pin",
                f"Pezzo inchiodato: {_piece_name(piece, square)}",
            )

    for square, piece in board.piece_map().items():
        if piece.piece_type == chess.KING:
            continue
        attackers = list(board.attackers(not piece.color, square))
        if not attackers:
            continue
        defenders = list(board.attackers(piece.color, square))
        if piece.piece_type in _VALUABLE_PIECES and not defenders:
            add_mark(
                square,
                "hanging",
                f"Pezzo sospeso: {_piece_name(piece, square)}",
            )
        if len(attackers) > len(defenders):
            add_mark(
                square,
                "attacker-advantage",
                (
                    f"Attaccanti > difensori su {_piece_name(piece, square)} "
                    f"({len(attackers)} contro {len(defenders)})"
                ),
            )
            for source in attackers:
                add_arrow(source, square, "attacker")
            for source in defenders:
                add_arrow(source, square, "defender")

    for color in chess.COLORS:
        for defender_square, defender in board.piece_map().items():
            if defender.color != color or defender.piece_type in {chess.PAWN, chess.KING}:
                continue
            defended_targets = []
            for target_square, target in board.piece_map().items():
                if (
                    target.color == color
                    and target_square != defender_square
                    and target.piece_type in _VALUABLE_PIECES
                    and board.is_attacked_by(not color, target_square)
                ):
                    defenders = board.attackers(color, target_square)
                    if len(defenders) == 1 and defender_square in defenders:
                        defended_targets.append(target_square)
            if len(defended_targets) >= 2:
                add_mark(
                    defender_square,
                    "overloaded",
                    (
                        f"Pezzo sovraccarico: {_piece_name(defender, defender_square)} "
                        f"difende {len(defended_targets)} pezzi attaccati"
                    ),
                )
                for target_square in defended_targets:
                    add_arrow(defender_square, target_square, "overload")

    for move in board.legal_moves:
        if not board.gives_check(move):
            continue
        after_move = board.copy()
        after_move.push(move)
        if after_move.is_checkmate():
            king_square = after_move.king(not board.turn)
            if king_square is not None:
                color = "Bianco" if board.turn == chess.WHITE else "Nero"
                add_mark(
                    king_square,
                    "mate-threat",
                    f"Matto in una mossa per il {color}",
                )
            break

    fork_candidates: list[tuple[int, chess.Move, list[tuple[chess.Square, chess.Piece]]]] = []
    for move in board.legal_moves:
        after_move = board.copy()
        after_move.push(move)
        fork_piece = after_move.piece_at(move.to_square)
        if fork_piece is None:
            continue
        attacked_targets: list[tuple[chess.Square, chess.Piece]] = []
        for square, target in after_move.piece_map().items():
            if (
                target.color != board.turn
                and target.piece_type in _FORK_TARGETS
                and after_move.is_attacked_by(board.turn, square)
            ):
                attacked_targets.append((square, target))
        if len(attacked_targets) >= 2:
            score = sum(
                10_000 if target.piece_type == chess.KING else
                900 if target.piece_type == chess.QUEEN else 500
                for _, target in attacked_targets
            )
            fork_candidates.append((score, move, attacked_targets))

    if fork_candidates:
        _, move, attacked_targets = max(fork_candidates, key=lambda candidate: candidate[0])
        fork_piece = board.piece_at(move.from_square)
        if fork_piece is not None:
            target_names = ", ".join(
                _piece_name(target, square) for square, target in attacked_targets
            )
            add_mark(
                move.to_square,
                "fork",
                (
                    "Minaccia di forchetta con "
                    f"{_piece_name(fork_piece, move.from_square)}: {target_names}"
                ),
            )

    return {"marks": marks, "arrows": arrows, "summary": summaries}
