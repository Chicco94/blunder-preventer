import { Chess } from "./chess.js";
import { analyzePositionMotifs } from "./motifs.js";

export default function(component) {
  const { parentElement, data, setStateValue } = component;
  const previousSolutionIndex = parentElement.querySelector(
    ".bp-solution-controls"
  )?.dataset.positionIndex;
  parentElement.querySelector(".bp-solution-controls")?.remove();
  parentElement.querySelector(".bp-motif-panel")?.remove();
  parentElement.querySelector(".bp-confirm-move-controls")?.remove();
  const mountedBoard = parentElement.querySelector(".bp-board");
  if (!mountedBoard) return;
  const game = new Chess(data.fen);
  const solutionBoards = [new Chess(data.fen)];
  const solutionBoard = new Chess(data.fen);
  for (const move of data.solution_moves || []) {
    solutionBoard.move(move);
    solutionBoards.push(new Chess(solutionBoard.fen()));
  }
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
  let stagedMove = null;
  let submitted = false;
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
  const renderPosition = (position) => {
    data.squares.forEach((square) => {
      const cell = board.querySelector(`[data-square="${square.name}"]`);
      const pieceData = position.get(square.name);
      let piece = cell.querySelector(".bp-piece");
      if (!pieceData) {
        piece?.remove();
        cell.setAttribute("aria-label", square.name);
        return;
      }
      if (!piece) {
        piece = document.createElement("img");
        piece.className = "bp-piece";
        piece.alt = "";
        piece.draggable = false;
        cell.appendChild(piece);
      }
      const color = pieceData.color === "w" ? "w" : "b";
      const pieceCode = `${color}${pieceData.type.toUpperCase()}`;
      piece.src = data.piece_images[pieceCode];
      cell.setAttribute("aria-label", `${square.name}, ${pieceData.type} ${color}`);
    });
  };
  const stageMove = (from, to, promotion) => {
    if (stagedMove || submitted || data.solution_active) return;
    try {
      game.move({ from, to, ...(promotion ? { promotion } : {}) });
    } catch (error) {
      moveStatus.textContent = `Mossa non valida: ${error.message}`;
      return;
    }
    stagedMove = { from, to, promotion };
    annotationsVisible = true;
    toggleMotifs.textContent = "Nascondi annotazioni";
    toggleMotifs.setAttribute("aria-expanded", "true");
    renderPosition(game);
    renderMotifs(analyzePositionMotifs(game));
    moveStatus.textContent = "Mossa provvisoria: controlla la posizione e gli aiuti, poi conferma.";
    confirmControls.hidden = false;
  };
  const undoStagedMove = () => {
    if (!stagedMove || submitted) return;
    game.undo();
    stagedMove = null;
    confirmControls.hidden = true;
    moveStatus.textContent = "";
    renderPosition(game);
    renderMotifs(analyzePositionMotifs(game));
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

  const confirmControls = document.createElement("div");
  confirmControls.className = "bp-confirm-move-controls";
  confirmControls.hidden = true;
  const moveStatus = document.createElement("span");
  moveStatus.className = "bp-confirm-move-status";
  moveStatus.setAttribute("role", "status");
  moveStatus.setAttribute("aria-live", "polite");
  const confirmMoveButton = document.createElement("button");
  confirmMoveButton.type = "button";
  confirmMoveButton.textContent = "Conferma mossa";
  const cancelMoveButton = document.createElement("button");
  cancelMoveButton.type = "button";
  cancelMoveButton.textContent = "Annulla mossa";
  confirmControls.append(moveStatus, confirmMoveButton, cancelMoveButton);
  motifPanel.after(confirmControls);

  const renderMotifs = (position) => {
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
    const summaries = position.summaries || position.summary || [];
    if (summaries.length) {
      for (const label of summaries) {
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
  renderMotifs(analyzePositionMotifs(data.solution_active
    ? solutionBoards[Math.min(1, solutionBoards.length - 1)]
    : game));
  confirmMoveButton.addEventListener("click", () => {
    if (!stagedMove || submitted) return;
    submitted = true;
    confirmMoveButton.disabled = true;
    cancelMoveButton.disabled = true;
    moveStatus.textContent = "Mossa confermata. Verifica della risposta...";
    submitMove(stagedMove.from, stagedMove.to, stagedMove.promotion);
  });
  cancelMoveButton.addEventListener("click", undoStagedMove);

  board.addEventListener("pointerdown", (event) => {
    const source = squareAt(event.target);
    if (event.button === 2) {
      if (!data.user_arrows_enabled || !source) return;
      event.preventDefault();
      board.setPointerCapture(event.pointerId);
      annotatedFrom = source.dataset.square;
      return;
    }
    if (data.solution_active || stagedMove || submitted) return;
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
        stageMove(draggedFrom, to, null);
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
      stageMove(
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
    solutionBoards.length === data.solution_moves.length + 1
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
      const position = solutionBoards[positionIndex];
      renderPosition(position);
      renderMotifs(analyzePositionMotifs(position));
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
