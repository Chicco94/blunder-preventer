"""Interactive, drag-and-drop chessboard built with a Streamlit v2 component."""

from __future__ import annotations

import base64
from pathlib import Path

import chess
import streamlit.components.v2 as components

from .motifs import analyze_position_motifs

_PIECE_ASSET_DIR = Path(__file__).parent / "assets" / "chessnut"
_PIECE_IMAGES = {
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
.bp-motif-badges {
  position: absolute;
  top: 1px;
  right: 1px;
  z-index: 4;
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 1px;
  max-width: 90%;
  pointer-events: auto;
}
.bp-motif-badge {
  display: grid;
  width: clamp(0.9rem, 3vw, 1.35rem);
  height: clamp(0.9rem, 3vw, 1.35rem);
  place-items: center;
  border: 1px solid #735500;
  border-radius: 50%;
  background: #ffe16b;
  color: #382900;
  font-size: clamp(0.55rem, 1.8vw, 0.9rem);
  line-height: 1;
}
.bp-piece {
  z-index: 1;
  width: 90%;
  height: 90%;
  object-fit: contain;
  cursor: grab;
  pointer-events: none;
}
.bp-piece.bp-dragging { opacity: 0.25; }
.bp-move-arrow {
  position: absolute;
  z-index: 2;
  top: 2px;
  left: 2px;
  width: calc(100% - 4px);
  height: calc(100% - 4px);
  pointer-events: none;
}
.bp-board.bp-motifs-hidden .bp-motif-badge,
.bp-board.bp-motifs-hidden .bp-motif-arrow-layer {
  display: none;
}
.bp-motif-panel {
  width: min(100%, 520px);
  margin: 0.35rem auto 0;
  color: var(--st-text-color);
  font-size: 0.85rem;
}
.bp-motif-panel button {
  border: 0;
  padding: 0.2rem 0;
  background: transparent;
  color: inherit;
  font: inherit;
  text-decoration: underline;
  cursor: pointer;
}
.bp-motif-list {
  margin: 0.2rem 0 0;
  padding-left: 1.2rem;
}
.bp-motif-empty {
  margin: 0.25rem 0 0;
  opacity: 0.8;
}
.bp-feedback {
  position: absolute;
  top: 50%;
  left: 50%;
  z-index: 4;
  width: 30%;
  height: 30%;
  opacity: 0.82;
  pointer-events: none;
  transform: translate(-50%, -50%);
  animation: bp-feedback-fade 1s ease-out forwards;
}
@keyframes bp-feedback-fade {
  0% { opacity: 0.82; transform: translate(-50%, -50%) scale(1); }
  70% { opacity: 0.72; transform: translate(-50%, -50%) scale(1.08); }
  100% { opacity: 0; transform: translate(-50%, -50%) scale(0.9); }
}
.bp-drag-ghost {
  position: fixed;
  z-index: 9999;
  width: 3.5rem;
  height: 3.5rem;
  pointer-events: none;
  object-fit: contain;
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
  cursor: pointer;
}
.bp-promotion-picker img { width: 2.5rem; height: 2.5rem; object-fit: contain; }
.bp-promotion-picker button:hover,
.bp-promotion-picker button:focus-visible { background: #77955666; }
.bp-board-help {
  margin: 0.5rem 0 0;
  color: var(--st-text-color);
  font-size: 0.9rem;
  text-align: center;
}
.bp-solution-controls {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 0.75rem;
  margin: 0.5rem auto;
  color: var(--st-text-color);
  font-size: 0.95rem;
}
.bp-solution-controls button {
  min-width: 2.5rem;
  min-height: 2.25rem;
  border: 1px solid var(--st-border-color, #888);
  border-radius: 0.35rem;
  background: var(--st-background-color, #fff);
  color: inherit;
  font-size: 1.25rem;
  cursor: pointer;
}
.bp-solution-controls button:disabled {
  opacity: 0.45;
  cursor: default;
}
"""
_JS = """
export default function(component) {
  const { parentElement, data, setStateValue } = component;
  const previousSolutionIndex = parentElement.querySelector(
    ".bp-solution-controls"
  )?.dataset.positionIndex;
  parentElement.querySelector(".bp-solution-controls")?.remove();
  parentElement.querySelector(".bp-motif-panel")?.remove();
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
      const piece = document.createElement("img");
      piece.className = "bp-piece";
      piece.src = data.piece_images[square.piece];
      piece.alt = "";
      piece.draggable = false;
      cell.appendChild(piece);
    }
    board.appendChild(cell);
  }

  const drawArrowLayer = (layer, arrows) => {
    board.querySelectorAll(`.${layer}`).forEach((arrow) => arrow.remove());
    const squareOrder = new Map(data.squares.map((square, index) => [square.name, index]));
    arrows.forEach((arrow, index) => {
      const from = squareOrder.get(arrow.from);
      const to = squareOrder.get(arrow.to);
      if (from === undefined || to === undefined) return;
      const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      svg.classList.add("bp-move-arrow", layer);
      svg.setAttribute("viewBox", "0 0 8 8");
      svg.setAttribute("preserveAspectRatio", "none");
      svg.setAttribute("aria-hidden", "true");
      const defs = document.createElementNS(svg.namespaceURI, "defs");
      const marker = document.createElementNS(svg.namespaceURI, "marker");
      const markerId = `bp-move-arrowhead-${layer}-${index}`;
      marker.setAttribute("id", markerId);
      marker.setAttribute("viewBox", "0 0 10 10");
      marker.setAttribute("refX", "8");
      marker.setAttribute("refY", "5");
      marker.setAttribute("markerWidth", "6");
      marker.setAttribute("markerHeight", "6");
      marker.setAttribute("orient", "auto");
      const arrowhead = document.createElementNS(svg.namespaceURI, "path");
      arrowhead.setAttribute("d", "M 0 0 L 10 5 L 0 10 z");
      arrowhead.setAttribute("fill", arrow.color);
      marker.appendChild(arrowhead);
      defs.appendChild(marker);
      svg.appendChild(defs);
      const line = document.createElementNS(svg.namespaceURI, "line");
      line.setAttribute("x1", `${from % 8 + 0.5}`);
      line.setAttribute("y1", `${Math.floor(from / 8) + 0.5}`);
      line.setAttribute("x2", `${to % 8 + 0.5}`);
      line.setAttribute("y2", `${Math.floor(to / 8) + 0.5}`);
      line.setAttribute("stroke", arrow.color);
      line.setAttribute("stroke-width", "0.12");
      line.setAttribute("stroke-linecap", "round");
      line.setAttribute("opacity", "0.82");
      if (arrow.kind === "defender" || arrow.kind === "overload") {
        line.setAttribute("stroke-dasharray", "0.2 0.12");
      }
      line.setAttribute("marker-end", `url(#${markerId})`);
      svg.appendChild(line);
      board.appendChild(svg);
    });
  };
  const historicalArrows = [
    ...(!data.solution_active ? [
      { move: data.move_arrow, color: "#e53935", marker: "played" },
      { move: data.opponent_move_arrow, color: "#ff9800", marker: "opponent" },
      { move: data.opponent_reply_arrow, color: "#2196f3", marker: "opponent-reply" },
    ] : []),
  ];
  drawArrowLayer(
    "bp-static-arrow-layer",
    historicalArrows
      .filter((arrow) => arrow.move)
      .map((arrow) => ({ ...arrow.move, color: arrow.color }))
  );
  const arrowStateKey = `__blunderPreventerUserArrows_${data.board_id}`;
  const userArrowsByBoard = window[arrowStateKey] || (window[arrowStateKey] = {});
  const userArrows = userArrowsByBoard[data.board_id] || [...(data.user_arrows || [])];
  const drawUserArrows = () => {
    userArrowsByBoard[data.board_id] = userArrows;
    drawArrowLayer(
      "bp-user-arrow-layer",
      userArrows.map((move) => ({ ...move, color: "#8e44ad" }))
    );
  };
  drawUserArrows();

  const feedbackStyles = {
    success: {
      fill: "#25a55b",
      shapes: [[
        "path",
        {
          d: "M25 50l16 16 31-34",
          fill: "none",
          stroke: "#fff",
          "stroke-width": 9,
          "stroke-linecap": "round",
          "stroke-linejoin": "round",
        },
      ]],
      background: "circle",
    },
    error: {
      fill: "#df3b3b",
      shapes: [[
        "path",
        {
          d: "M34 34l28 28M62 34L34 62",
          fill: "none",
          stroke: "#fff",
          "stroke-width": 9,
          "stroke-linecap": "round",
        },
      ]],
      background: "circle",
    },
    warning: {
      fill: "#f0bb32",
      shapes: [
        [
          "path",
          {
            d: "M48 13L88 82H8z",
            fill: "#f0bb32",
            stroke: "#fff",
            "stroke-width": 4,
            "stroke-linejoin": "round",
          },
        ],
        [
          "path",
          {
            d: "M48 36v23M48 70v1",
            fill: "none",
            stroke: "#513d05",
            "stroke-width": 8,
            "stroke-linecap": "round",
          },
        ],
      ],
      background: null,
    },
  };
  const feedbackStyle = feedbackStyles[data.feedback];
  if (feedbackStyle) {
    const feedback = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    feedback.classList.add("bp-feedback");
    feedback.setAttribute("viewBox", "0 0 96 96");
    feedback.setAttribute("aria-hidden", "true");
    if (feedbackStyle.background) {
      const background = document.createElementNS(feedback.namespaceURI, feedbackStyle.background);
      background.setAttribute("cx", "48");
      background.setAttribute("cy", "48");
      background.setAttribute("r", "43");
      background.setAttribute("fill", feedbackStyle.fill);
      background.setAttribute("stroke", "#fff");
      background.setAttribute("stroke-width", "4");
      feedback.appendChild(background);
    }
    for (const [tag, attributes] of feedbackStyle.shapes) {
      const shape = document.createElementNS(feedback.namespaceURI, tag);
      for (const [attribute, value] of Object.entries(attributes)) {
        shape.setAttribute(attribute, value);
      }
      feedback.appendChild(shape);
    }
    board.appendChild(feedback);
    window.setTimeout(() => feedback.remove(), 1000);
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
  let annotatedFrom = null;
  let ghost = null;
  let promotionPicker = null;
  const squareAt = (target) => target instanceof Element ? target.closest(".bp-square") : null;
  const boardRoot = board.getRootNode();
  const elementAtPointer = (event) =>
    boardRoot.elementFromPoint?.(event.clientX, event.clientY) ??
    document.elementFromPoint(event.clientX, event.clientY) ??
    event.target;
  board.addEventListener("contextmenu", (event) => {
    if (data.user_arrows_enabled && squareAt(event.target)) event.preventDefault();
  });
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
    const pieceCodes = data.turn === "white"
      ? { q: "wQ", r: "wR", b: "wB", n: "wN" }
      : { q: "bQ", r: "bR", b: "bB", n: "bN" };
    for (const promotion of options) {
      const button = document.createElement("button");
      button.type = "button";
      button.dataset.promotion = promotion;
      const piece = document.createElement("img");
      piece.src = data.piece_images[pieceCodes[promotion]];
      piece.alt = "";
      button.appendChild(piece);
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
  const motifIcons = {
    pin: "📌",
    "mate-threat": "♚",
    hanging: "⚠",
    fork: "⚔",
    "attacker-advantage": "⚖",
    overloaded: "↔",
  };
  let annotationsVisible = true;
  const motifPanel = document.createElement("section");
  motifPanel.className = "bp-motif-panel";
  const toggleMotifs = document.createElement("button");
  toggleMotifs.type = "button";
  toggleMotifs.textContent = "Nascondi annotazioni";
  toggleMotifs.setAttribute("aria-expanded", "true");
  const motifContent = document.createElement("div");
  const arrowLegend = document.createElement("p");
  arrowLegend.textContent = (
    "Frecce gialle piene: attaccanti; tratteggiate: difensori o pezzi sovraccarichi."
  );
  const motifList = document.createElement("ul");
  motifList.className = "bp-motif-list";
  motifContent.append(arrowLegend, motifList);
  motifPanel.append(toggleMotifs, motifContent);
  board.after(motifPanel);

  const renderMotifs = (positionIndex) => {
    const position = data.motif_positions?.[positionIndex] || {
      marks: [],
      arrows: [],
      summary: [],
    };
    board.querySelectorAll(".bp-motif-badges").forEach((badges) => badges.remove());
    for (const mark of position.marks) {
      const cell = board.querySelector(`[data-square="${mark.square}"]`);
      if (!cell) continue;
      let badges = cell.querySelector(".bp-motif-badges");
      if (!badges) {
        badges = document.createElement("span");
        badges.className = "bp-motif-badges";
        cell.appendChild(badges);
      }
      const badge = document.createElement("span");
      badge.className = "bp-motif-badge";
      badge.textContent = motifIcons[mark.kind] || "•";
      badge.title = mark.label;
      badge.setAttribute("aria-label", mark.label);
      badges.appendChild(badge);
    }

    motifList.replaceChildren();
    if (position.summary.length) {
      for (const label of position.summary) {
        const item = document.createElement("li");
        item.textContent = label;
        motifList.appendChild(item);
      }
    } else {
      const empty = document.createElement("li");
      empty.className = "bp-motif-empty";
      empty.textContent = "Nessun motivo rilevato in questa posizione.";
      motifList.appendChild(empty);
    }
    drawArrowLayer(
      "bp-motif-arrow-layer",
      position.arrows.map((arrow) => ({ ...arrow, color: "#f2c230" }))
    );
    board.classList.toggle("bp-motifs-hidden", !annotationsVisible);
    motifContent.hidden = !annotationsVisible;
  };
  toggleMotifs.addEventListener("click", () => {
    annotationsVisible = !annotationsVisible;
    toggleMotifs.textContent = annotationsVisible
      ? "Nascondi annotazioni"
      : "Mostra annotazioni";
    toggleMotifs.setAttribute("aria-expanded", String(annotationsVisible));
    board.classList.toggle("bp-motifs-hidden", !annotationsVisible);
    motifContent.hidden = !annotationsVisible;
  });
  renderMotifs(data.solution_active ? 1 : 0);

  board.addEventListener("pointerdown", (event) => {
    const source = squareAt(event.target);
    if (event.button === 2) {
      if (!data.user_arrows_enabled || !source) return;
      event.preventDefault();
      board.setPointerCapture(event.pointerId);
      annotatedFrom = source.dataset.square;
      return;
    }
    if (data.solution_active) return;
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
    ghost = document.createElement("img");
    ghost.className = "bp-drag-ghost";
    ghost.src = source.querySelector(".bp-piece").src;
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
    if (annotatedFrom) {
      const destination = squareAt(elementAtPointer(event));
      const to = destination?.dataset.square;
      const from = annotatedFrom;
      annotatedFrom = null;
      if (to && to !== from) {
        const arrows = [...userArrows];
        const existingIndex = arrows.findIndex(
          (arrow) => arrow.from === from && arrow.to === to
        );
        if (existingIndex >= 0) {
          arrows.splice(existingIndex, 1);
        } else {
          arrows.push({ from, to });
        }
        userArrows.splice(0, userArrows.length, ...arrows);
        drawUserArrows();
      }
      return;
    }
    if (!draggedFrom) return;
    const destination = squareAt(elementAtPointer(event));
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
  board.addEventListener("pointercancel", () => {
    annotatedFrom = null;
    clearDrag();
  });

  if (
    data.solution_active &&
    data.solution_moves?.length &&
    data.solution_positions?.length === data.solution_moves.length + 1
  ) {
    const controls = document.createElement("div");
    controls.className = "bp-solution-controls";
    const previous = document.createElement("button");
    previous.type = "button";
    previous.textContent = "←";
    previous.setAttribute("aria-label", "Mossa precedente");
    const status = document.createElement("span");
    status.setAttribute("aria-live", "polite");
    const next = document.createElement("button");
    next.type = "button";
    next.textContent = "→";
    next.setAttribute("aria-label", "Mossa successiva");
    controls.append(previous, status, next);
    controls.dataset.positionIndex = "1";
    board.after(controls);

    let positionIndex = previousSolutionIndex === undefined
      ? Math.min(1, data.solution_moves.length)
      : Math.max(
        0,
        Math.min(Number(previousSolutionIndex), data.solution_moves.length)
      );
    const updatePosition = () => {
      controls.dataset.positionIndex = String(positionIndex);
      const position = data.solution_positions[positionIndex];
      data.squares.forEach((square, index) => {
        const cell = board.children[index];
        const pieceCode = position[index];
        let piece = cell.querySelector(".bp-piece");
        if (!pieceCode) {
          piece?.remove();
          return;
        }
        if (!piece) {
          piece = document.createElement("img");
          piece.className = "bp-piece";
          piece.alt = "";
          piece.draggable = false;
          cell.appendChild(piece);
        }
        piece.src = data.piece_images[pieceCode];
      });
      renderMotifs(positionIndex);
      status.textContent = positionIndex
        ? `Mossa ${positionIndex}/${data.solution_moves.length} · ${
          data.solution_moves[positionIndex - 1]
        }`
        : "Posizione iniziale";
      previous.disabled = positionIndex === 0;
      next.disabled = positionIndex === data.solution_moves.length;
    };
    previous.addEventListener("click", () => {
      if (positionIndex > 0) {
        positionIndex -= 1;
        updatePosition();
      }
    });
    next.addEventListener("click", () => {
      if (positionIndex < data.solution_moves.length) {
        positionIndex += 1;
        updatePosition();
      }
    });
    updatePosition();
  }
}
"""

_CHESSBOARD = components.component(
    "blunder_preventer.chessboard",
    html=_HTML,
    css=_CSS,
    js=_JS,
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
    solution_positions: list[list[str | None]] = []
    motif_positions: list[dict[str, list[dict[str, str]] | list[str]]] = []

    def position_pieces(position: chess.Board) -> list[str | None]:
        pieces: list[str | None] = []
        for square in squares:
            piece = position.piece_at(chess.parse_square(str(square["name"])))
            pieces.append(
                f"{'w' if piece.color else 'b'}{piece.symbol().upper()}"
                if piece
                else None
            )
        return pieces

    solution_board = board.copy()
    solution_positions.append(position_pieces(solution_board))
    motif_positions.append(analyze_position_motifs(solution_board))
    if solution_active and not solution_moves:
        raise ValueError("Non ci sono mosse disponibili da mostrare.")
    for move in solution_moves or []:
        if move not in solution_board.legal_moves:
            raise ValueError("La linea della soluzione contiene una mossa non legale.")
        serialized_solution_moves.append(solution_board.san(move))
        solution_board.push(move)
        solution_positions.append(position_pieces(solution_board))
        motif_positions.append(analyze_position_motifs(solution_board))
    return {
        "board_id": board_id,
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
        "solution_positions": solution_positions,
        "motif_positions": motif_positions,
        "feedback": feedback,
        "piece_images": _PIECE_IMAGES,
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
    return _CHESSBOARD(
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
