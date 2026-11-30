"""Interactive, drag-and-drop chessboard built with a Streamlit v2 component."""

from __future__ import annotations

import chess
import streamlit.components.v2 as components

PIECE_SYMBOLS = {
    "P": "♙",
    "N": "♘",
    "B": "♗",
    "R": "♖",
    "Q": "♕",
    "K": "♔",
    "p": "♟",
    "n": "♞",
    "b": "♝",
    "r": "♜",
    "q": "♛",
    "k": "♚",
}

_HTML = '<div class="bp-board" role="grid" aria-label="Scacchiera"></div>'
_CSS = """
.bp-board {
  display: grid;
  position: relative;
  grid-template-columns: repeat(8, minmax(0, 1fr));
  width: min(100%, 520px);
  margin: 0 auto;
  overflow: hidden;
  border: 2px solid #434343;
  border-radius: 4px;
  user-select: none;
  touch-action: none;
}
.bp-square {
  position: relative;
  display: grid;
  place-items: center;
  aspect-ratio: 1;
  min-width: 0;
  font-size: clamp(1.7rem, 8vw, 3.65rem);
  line-height: 1;
  cursor: default;
}
.bp-square.light { background: #f0d9b5; }
.bp-square.dark { background: #779556; }
.bp-square.bp-source { cursor: grab; }
.bp-square.bp-target::after {
  position: absolute;
  width: 25%;
  height: 25%;
  border-radius: 50%;
  background: #20202055;
  content: "";
}
.bp-square.bp-target.bp-capture::after {
  width: 88%;
  height: 88%;
  border: 5px solid #20202066;
  background: transparent;
}
.bp-piece {
  z-index: 1;
  color: #171717;
  font-family: "Segoe UI Symbol", "DejaVu Sans", sans-serif;
  cursor: grab;
  -webkit-text-stroke: 0.6px #fff;
}
.bp-piece.bp-black { color: #171717; -webkit-text-stroke: 0.5px #fff; }
.bp-piece.bp-white { color: #fff; -webkit-text-stroke: 1.2px #171717; }
.bp-piece.bp-dragging { opacity: 0.25; }
.bp-drag-ghost {
  position: fixed;
  z-index: 9999;
  pointer-events: none;
  font-family: "Segoe UI Symbol", "DejaVu Sans", sans-serif;
  font-size: 3.5rem;
  line-height: 1;
  transform: translate(-50%, -50%);
  filter: drop-shadow(0 2px 2px #0008);
}
.bp-promotion-picker {
  position: absolute;
  z-index: 2;
  display: flex;
  padding: 0.25rem;
  gap: 0.15rem;
  border: 1px solid #777;
  border-radius: 0.5rem;
  background: var(--st-background-color, #fff);
  box-shadow: 0 2px 8px #0005;
}
.bp-promotion-picker button {
  display: grid;
  width: 2.8rem;
  height: 2.8rem;
  place-items: center;
  border: 0;
  border-radius: 0.25rem;
  background: transparent;
  color: var(--st-text-color, #222);
  font-family: "Segoe UI Symbol", "DejaVu Sans", sans-serif;
  font-size: 2.25rem;
  cursor: pointer;
}
.bp-promotion-picker button:hover,
.bp-promotion-picker button:focus-visible { background: #77955666; }
.bp-board-help {
  margin: 0.5rem 0 0;
  color: var(--st-text-color);
  font-size: 0.9rem;
  text-align: center;
}
"""
_JS = """
export default function(component) {
  const { parentElement, data, setStateValue } = component;
  const mountedBoard = parentElement.querySelector(".bp-board");
  if (!mountedBoard) return;
  const board = mountedBoard.cloneNode(false);
  mountedBoard.replaceWith(board);

  board.replaceChildren();
  for (const square of data.squares) {
    const cell = document.createElement("div");
    cell.className = `bp-square ${square.light ? "light" : "dark"}`;
    cell.dataset.square = square.name;
    cell.setAttribute("role", "gridcell");
    cell.setAttribute("aria-label", square.label);
    if (square.piece) {
      const piece = document.createElement("span");
      piece.className = `bp-piece ${square.piece.color}`;
      piece.textContent = square.piece.symbol;
      piece.draggable = false;
      cell.appendChild(piece);
    }
    board.appendChild(cell);
  }

  const moveTargets = new Map();
  for (const move of data.legal_moves) {
    const targets = moveTargets.get(move.from) || new Map();
    const promotions = targets.get(move.to) || [];
    if (move.promotion && !promotions.includes(move.promotion)) {
      promotions.push(move.promotion);
    }
    targets.set(move.to, promotions);
    moveTargets.set(move.from, targets);
  }

  let draggedFrom = null;
  let ghost = null;
  let promotionPicker = null;
  const squareAt = (target) => target instanceof Element ? target.closest(".bp-square") : null;
  const submitMove = (from, to, promotion) => {
    setStateValue("move", {
      from,
      to,
      promotion,
      nonce: `${Date.now()}-${Math.random().toString(36).slice(2)}`
    });
  };
  const showPromotionPicker = (from, to, options, destination) => {
    promotionPicker?.remove();
    promotionPicker = document.createElement("div");
    promotionPicker.className = "bp-promotion-picker";
    promotionPicker.setAttribute("role", "group");
    promotionPicker.setAttribute("aria-label", "Scegli il pezzo per la promozione");
    const pieceSymbols = data.turn === "white"
      ? { q: "♕", r: "♖", b: "♗", n: "♘" }
      : { q: "♛", r: "♜", b: "♝", n: "♞" };
    for (const promotion of options) {
      const button = document.createElement("button");
      button.type = "button";
      button.dataset.promotion = promotion;
      button.textContent = pieceSymbols[promotion];
      button.setAttribute("aria-label", {
        q: "Promuovi a donna", r: "Promuovi a torre",
        b: "Promuovi ad alfiere", n: "Promuovi a cavallo"
      }[promotion]);
      promotionPicker.appendChild(button);
    }
    const cancel = document.createElement("button");
    cancel.type = "button";
    cancel.dataset.cancelPromotion = "true";
    cancel.textContent = "×";
    cancel.setAttribute("aria-label", "Annulla promozione");
    promotionPicker.appendChild(cancel);
    board.appendChild(promotionPicker);
    const squareRect = destination.getBoundingClientRect();
    const boardRect = board.getBoundingClientRect();
    const left = squareRect.left - boardRect.left;
    const top = squareRect.top - boardRect.top;
    promotionPicker.style.left = `${Math.max(0, Math.min(left, board.clientWidth - 250))}px`;
    promotionPicker.style.top = `${Math.max(0, Math.min(top, board.clientHeight - 55))}px`;
    promotionPicker.dataset.from = from;
    promotionPicker.dataset.to = to;
  };
  const clearDrag = () => {
    board.querySelectorAll(".bp-source, .bp-target, .bp-capture, .bp-dragging")
      .forEach((element) => element.classList.remove(
        "bp-source", "bp-target", "bp-capture", "bp-dragging"
      ));
    if (ghost) ghost.remove();
    ghost = null;
    draggedFrom = null;
  };

  board.addEventListener("pointerdown", (event) => {
    const source = squareAt(event.target);
    if (!source || !moveTargets.has(source.dataset.square) || event.button !== 0) return;
    event.preventDefault();
    board.setPointerCapture(event.pointerId);
    draggedFrom = source.dataset.square;
    source.classList.add("bp-source", "bp-dragging");
    for (const destination of moveTargets.get(draggedFrom).keys()) {
      const cell = board.querySelector(`[data-square="${destination}"]`);
      if (!cell) continue;
      cell.classList.add("bp-target");
      if (cell.querySelector(".bp-piece")) cell.classList.add("bp-capture");
    }
    ghost = document.createElement("div");
    ghost.className = "bp-drag-ghost";
    ghost.textContent = source.querySelector(".bp-piece").textContent;
    const pieceColor = data.squares.find((item) => item.name === draggedFrom).piece.color;
    ghost.style.color = pieceColor === "bp-white" ? "#fff" : "#171717";
    parentElement.appendChild(ghost);
    ghost.style.left = `${event.clientX}px`;
    ghost.style.top = `${event.clientY}px`;
  });

  board.addEventListener("pointermove", (event) => {
    if (!ghost) return;
    ghost.style.left = `${event.clientX}px`;
    ghost.style.top = `${event.clientY}px`;
  });

  board.addEventListener("pointerup", (event) => {
    if (!draggedFrom) return;
    const hit = parentElement.elementFromPoint?.(event.clientX, event.clientY);
    const destination = squareAt(hit ?? event.target);
    const to = destination?.dataset.square;
    const options = to ? moveTargets.get(draggedFrom)?.get(to) : null;
    if (options) {
      if (options.length) {
        showPromotionPicker(draggedFrom, to, options, destination);
      } else {
        submitMove(draggedFrom, to, null);
      }
    }
    clearDrag();
  });
  board.addEventListener("click", (event) => {
    const button = event.target instanceof Element
      ? event.target.closest("button[data-promotion], button[data-cancel-promotion]")
      : null;
    if (!button || !promotionPicker) return;
    if (button.dataset.promotion) {
      submitMove(
        promotionPicker.dataset.from, promotionPicker.dataset.to, button.dataset.promotion
      );
    }
    promotionPicker.remove();
    promotionPicker = null;
  });
  board.addEventListener("pointercancel", clearDrag);
}
"""

_CHESSBOARD = components.component(
    "blunder_preventer.chessboard",
    html=_HTML,
    css=_CSS,
    js=_JS,
)


def build_board_data(fen: str) -> dict[str, object]:
    """Create a display and legal-move payload from a chess position."""
    board = chess.Board(fen)
    ranks = range(7, -1, -1) if board.turn == chess.WHITE else range(8)
    files = range(8) if board.turn == chess.WHITE else range(7, -1, -1)
    squares: list[dict[str, object]] = []
    for rank in ranks:
        for file_index in files:
            square_index = chess.square(file_index, rank)
            piece = board.piece_at(square_index)
            piece_data = None
            if piece:
                symbol = piece.symbol()
                piece_data = {
                    "symbol": PIECE_SYMBOLS[symbol],
                    "color": "bp-white" if piece.color else "bp-black",
                }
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
    return {
        "squares": squares,
        "legal_moves": legal_moves,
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


def render_chessboard(fen: str, *, key: str):
    """Mount the interactive board and return its latest move event."""
    return _CHESSBOARD(
        data=build_board_data(fen),
        default={"move": None},
        key=key,
        on_move_change=lambda: None,
        width="stretch",
        height=570,
    )
