import { Chess } from "./chess.js";
import { analyzePositionMotifs } from "./motifs.js";

const ICONS = {
  pin: "📌",
  "mate-threat": "♚",
  hanging: "⚠",
  fork: "⚔",
  "attacker-advantage": "⚖",
  overloaded: "↔",
  "forced-mate": "M",
};
const FORCED_MATE_MAX_MOVES = 3;
const PIECE_NAMES = {
  p: "pedone",
  n: "cavallo",
  b: "alfiere",
  r: "torre",
  q: "donna",
  k: "re",
};

export default function(component) {
  const { parentElement, data } = component;
  const host = parentElement.querySelector(".bp-play-chess");
  if (!host) return;
  host.replaceChildren();

  const layout = document.createElement("div");
  layout.className = "bp-play";
  layout.innerHTML = `
    <section>
      <div class="bp-play-controls">
        <label>Forza motore
          <select class="bp-level">
            <option value="1600">1600 ELO</option>
            <option value="1800" selected>1800 ELO</option>
            <option value="2000">2000 ELO</option>
          </select>
        </label>
        <label>Gioca con
          <select class="bp-color">
            <option value="w" selected>Bianco</option>
            <option value="b">Nero</option>
          </select>
        </label>
        <label class="bp-confirm-mode-control">
          <input class="bp-confirm-mode" type="checkbox" checked>
          Conferma la mossa prima della risposta
        </label>
        <button class="bp-new-game" type="button">Nuova partita</button>
      </div>
      <div class="bp-play-board" role="grid" aria-label="Scacchiera"></div>
      <p class="bp-play-status" role="status" aria-live="polite">Avvio Stockfish WASM...</p>
      <p class="bp-play-small">Clicca un pezzo e poi la casella di destinazione; le mosse legali sono evidenziate.</p>
      <p class="bp-play-small">Le mosse vengono elaborate nel browser. I livelli ELO sono indicativi.</p>
      <details class="bp-play-help">
        <summary>Configura gli aiuti sulla scacchiera</summary>
        <div class="bp-play-help-options">
          <label><input type="checkbox" data-help="pin" checked> Pezzi inchiodati</label>
          <label><input type="checkbox" data-help="mate-threat" checked> Minacce di matto</label>
          <label><input type="checkbox" data-help="hanging" checked> Pezzi sospesi</label>
          <label><input type="checkbox" data-help="fork" checked> Minacce di forchetta</label>
          <label><input type="checkbox" data-help="forced-mate" checked> Matto forzato fino a 3 mosse</label>
          <label><input type="checkbox" data-help="attacker-advantage" checked> Squilibrio attaccanti/difensori</label>
          <label><input type="checkbox" data-help="overloaded" checked> Pezzi sovraccarichi</label>
          <label><input type="checkbox" data-help="attacker-arrows" checked> Frecce attaccanti e difensori</label>
          <label><input type="checkbox" data-help="overload-arrows" checked> Frecce dei pezzi sovraccarichi</label>
        </div>
      </details>
    </section>
    <aside class="bp-play-side">
      <h3>Partita</h3>
      <p class="bp-play-turn"></p>
      <p class="bp-play-evaluation" aria-live="polite">Valutazione Stockfish: —</p>
      <section class="bp-play-captures" aria-label="Pezzi catturati">
        <strong>Pezzi catturati</strong>
        <div><span>Bianco:</span> <span class="bp-captured-white">—</span></div>
        <div><span>Nero:</span> <span class="bp-captured-black">—</span></div>
      </section>
      <div class="bp-play-actions">
        <button class="bp-confirm-move" type="button" hidden>Conferma mossa</button>
        <button class="bp-undo" type="button" disabled>Annulla mossa</button>
      </div>
      <ol class="bp-play-moves" aria-label="Mosse giocate"></ol>
      <section class="bp-play-motifs">
        <strong>Minacce e tatticismi</strong>
        <ul class="bp-play-motif-list"></ul>
        <p class="bp-play-small bp-play-motif-empty">Nessuna minaccia rilevata.</p>
        <p class="bp-play-small bp-play-mate-status" aria-live="polite" hidden></p>
        <p class="bp-play-small">Frecce gialle: attaccanti, difensori e pezzi sovraccarichi.</p>
      </section>
    </aside>`;
  host.appendChild(layout);

  const boardElement = layout.querySelector(".bp-play-board");
  const statusElement = layout.querySelector(".bp-play-status");
  const turnElement = layout.querySelector(".bp-play-turn");
  const movesElement = layout.querySelector(".bp-play-moves");
  const motifList = layout.querySelector(".bp-play-motif-list");
  const motifEmpty = layout.querySelector(".bp-play-motif-empty");
  const mateStatusElement = layout.querySelector(".bp-play-mate-status");
  const evaluationElement = layout.querySelector(".bp-play-evaluation");
  const capturedWhiteElement = layout.querySelector(".bp-captured-white");
  const capturedBlackElement = layout.querySelector(".bp-captured-black");
  const confirmButton = layout.querySelector(".bp-confirm-move");
  const undoButton = layout.querySelector(".bp-undo");
  const levelSelect = layout.querySelector(".bp-level");
  const colorSelect = layout.querySelector(".bp-color");
  const confirmModeCheckbox = layout.querySelector(".bp-confirm-mode");
  const helpCheckboxes = [...layout.querySelectorAll("[data-help]")];
  const helpSettings = Object.fromEntries(
    helpCheckboxes.map((checkbox) => [checkbox.dataset.help, checkbox.checked])
  );
  let game = new Chess();
  let humanColor = "w";
  let selectedSquare = null;
  let engine = null;
  let engineReady = false;
  let engineSearching = false;
  let awaitingConfirmation = false;
  let lastEngineEvaluation = null;
  let gameNumber = 0;
  let destroyed = false;
  let isTerminal = false;
  let squareNames = [];
  let motifCacheFen = null;
  let motifCache = null;
  let mateWorker = null;
  let mateSearchId = 0;
  let forcedMateMark = null;
  let mateSearchStatus = "";

  const colorName = (color) => color === "w" ? "Bianco" : "Nero";
  const pieceName = (piece, square) =>
    `${PIECE_NAMES[piece.type]} ${colorName(piece.color).toLowerCase()} in ${square}`;

  const displaySquareNames = (color) => {
    const files = color === "w" ? "abcdefgh" : "hgfedcba";
    const ranks = color === "w" ? "87654321" : "12345678";
    return [...ranks].flatMap((rank) => [...files].map((file) => `${file}${rank}`));
  };
  const squarePosition = (square) => {
    const file = square.charCodeAt(0) - 97;
    const rank = Number(square[1]) - 1;
    return humanColor === "w"
      ? { x: file, y: 7 - rank }
      : { x: 7 - file, y: rank };
  };

  const renderArrows = (arrows) => {
    boardElement.querySelector(".bp-play-arrows")?.remove();
    if (!arrows.length) return;
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.classList.add("bp-play-arrows");
    svg.setAttribute("viewBox", "0 0 8 8");
    svg.setAttribute("preserveAspectRatio", "none");
    svg.setAttribute("aria-hidden", "true");
    const defs = document.createElementNS(svg.namespaceURI, "defs");
    svg.appendChild(defs);
    arrows.forEach((arrow, index) => {
      const from = squarePosition(arrow.from);
      const to = squarePosition(arrow.to);
      const marker = document.createElementNS(svg.namespaceURI, "marker");
      const markerId = `bp-play-arrow-${gameNumber}-${index}`;
      marker.setAttribute("id", markerId);
      marker.setAttribute("viewBox", "0 0 10 10");
      marker.setAttribute("refX", "8");
      marker.setAttribute("refY", "5");
      marker.setAttribute("markerWidth", "6");
      marker.setAttribute("markerHeight", "6");
      marker.setAttribute("orient", "auto");
      const head = document.createElementNS(svg.namespaceURI, "path");
      head.setAttribute("d", "M 0 0 L 10 5 L 0 10 z");
      head.setAttribute("fill", "#f4c430");
      marker.appendChild(head);
      defs.appendChild(marker);
      const line = document.createElementNS(svg.namespaceURI, "line");
      line.setAttribute("x1", `${from.x + 0.5}`);
      line.setAttribute("y1", `${from.y + 0.5}`);
      line.setAttribute("x2", `${to.x + 0.5}`);
      line.setAttribute("y2", `${to.y + 0.5}`);
      line.setAttribute("stroke", "#f4c430");
      line.setAttribute("stroke-width", "0.12");
      line.setAttribute("stroke-linecap", "round");
      line.setAttribute("opacity", "0.85");
      if (arrow.kind === "defender" || arrow.kind === "overload") {
        line.setAttribute("stroke-dasharray", "0.2 0.12");
      }
      line.setAttribute("marker-end", `url(#${markerId})`);
      svg.appendChild(line);
    });
    boardElement.appendChild(svg);
  };

  const renderCapturedPieces = () => {
    const captured = { w: [], b: [] };
    for (const move of game.history({ verbose: true })) {
      if (move.captured) captured[move.color].push(move.captured);
    }
    for (const [color, element] of [
      ["w", capturedWhiteElement],
      ["b", capturedBlackElement],
    ]) {
      element.replaceChildren();
      if (!captured[color].length) {
        element.textContent = "—";
        continue;
      }
      for (const type of captured[color]) {
        const piece = document.createElement("img");
        piece.className = "bp-captured-piece";
        piece.src = data.piece_images[
          `${color === "w" ? "b" : "w"}${type.toUpperCase()}`
        ];
        piece.alt = PIECE_NAMES[type];
        piece.title = PIECE_NAMES[type];
        element.appendChild(piece);
      }
    }
  };

  const cancelForcedMateSearch = (clearResult = false) => {
    mateSearchId += 1;
    if (mateWorker) {
      mateWorker.terminate();
      mateWorker = null;
    }
    if (clearResult) {
      forcedMateMark = null;
      mateSearchStatus = "";
    }
  };

  const searchForcedMate = () => {
    cancelForcedMateSearch(true);
    if (!awaitingConfirmation || !helpSettings["forced-mate"]) return;

    const fen = game.fen();
    const searchId = mateSearchId;
    mateSearchStatus = `Ricerca matto forzato fino a ${FORCED_MATE_MAX_MOVES} mosse...`;
    let worker;
    try {
      worker = new Worker(
        new URL("./forced_mate_worker.js", import.meta.url),
        { type: "module", name: "blunder-preventer-forced-mate" }
      );
    } catch (error) {
      mateSearchStatus = `Ricerca del matto non riuscita: ${error.message}`;
      render();
      return;
    }
    mateWorker = worker;
    worker.onmessage = ({ data: result }) => {
      if (searchId !== mateSearchId || fen !== game.fen() || destroyed) return;
      worker.terminate();
      mateWorker = null;
      if (result.error) {
        mateSearchStatus = `Ricerca del matto non riuscita: ${result.error}`;
      } else if (result.found) {
        const attacker = colorName(result.attacker);
        forcedMateMark = {
          square: result.kingSquare,
          kind: "forced-mate",
          mateMoves: result.mateMoves,
          label: `Matto forzato in ${result.mateMoves} mosse per ${attacker}: ${result.line.join(" ")}`,
        };
        mateSearchStatus = "";
      } else if (result.complete) {
        mateSearchStatus = `Nessun matto forzato entro ${FORCED_MATE_MAX_MOVES} mosse.`;
      } else {
        mateSearchStatus = "Ricerca incompleta: raggiunto il limite di calcolo.";
      }
      render();
    };
    worker.onerror = (event) => {
      if (searchId !== mateSearchId || destroyed) return;
      worker.terminate();
      mateWorker = null;
      mateSearchStatus = `Errore nella ricerca del matto: ${event.message || "worker non disponibile"}`;
      render();
    };
    worker.postMessage({
      fen,
      history: game.history(),
      maxMoves: FORCED_MATE_MAX_MOVES,
    });
    render();
  };

  const render = () => {
    selectedSquare = selectedSquare && game.get(selectedSquare) ? selectedSquare : null;
    squareNames = displaySquareNames(humanColor);
    const legalMoves = game.moves({ verbose: true });
    const positionFen = game.fen();
    if (positionFen !== motifCacheFen) {
      motifCache = analyzePositionMotifs(game);
      motifCacheFen = positionFen;
    }
    const marks = forcedMateMark && forcedMateMark.square
      ? [...motifCache.marks, forcedMateMark]
      : motifCache.marks;
    boardElement.replaceChildren();
    for (const square of squareNames) {
      const file = square.charCodeAt(0) - 97;
      const rank = Number(square[1]) - 1;
      const piece = game.get(square);
      const cell = document.createElement("div");
      cell.className = `bp-play-square ${(file + rank) % 2 ? "dark" : "light"}`;
      cell.dataset.square = square;
      cell.setAttribute("role", "gridcell");
      cell.setAttribute("aria-label", piece ? `${square}, ${pieceName(piece, square)}` : square);
      if (square === selectedSquare) cell.classList.add("selected");
      if (selectedSquare && legalMoves.some((move) => move.from === selectedSquare && move.to === square)) {
        cell.classList.add("legal-target");
        if (piece) cell.classList.add("capture");
      }
      if (piece) {
        const image = document.createElement("img");
        image.className = "bp-play-piece";
        image.alt = "";
        image.draggable = false;
        image.src = data.piece_images[`${piece.color}${piece.type.toUpperCase()}`];
        cell.appendChild(image);
      }
      const squareMarks = marks.filter(
        (mark) => mark.square === square && helpSettings[mark.kind]
      );
      if (squareMarks.length) {
        const badges = document.createElement("span");
        badges.className = "bp-play-badges";
        for (const mark of squareMarks) {
          const badge = document.createElement("span");
          badge.className = "bp-play-badge";
          badge.textContent = mark.kind === "forced-mate"
            ? `M${mark.mateMoves}`
            : ICONS[mark.kind] || "•";
          badge.title = mark.label;
          badge.setAttribute("aria-label", mark.label);
          badges.appendChild(badge);
        }
        cell.appendChild(badges);
      }
      cell.addEventListener("click", () => handleSquareClick(square));
      boardElement.appendChild(cell);
    }
    const visibleArrows = motifCache.arrows.filter((arrow) =>
      arrow.kind === "overload"
        ? helpSettings.overloaded && helpSettings["overload-arrows"]
        : helpSettings["attacker-advantage"] && helpSettings["attacker-arrows"]
    );
    renderArrows(visibleArrows);
    motifList.replaceChildren();
    const visibleSummaries = [...new Set(
      marks
        .filter((mark) => helpSettings[mark.kind])
        .map((mark) => mark.label)
    )];
    visibleSummaries.forEach((summary) => {
      const item = document.createElement("li");
      item.textContent = summary;
      motifList.appendChild(item);
    });
    mateStatusElement.textContent = mateSearchStatus;
    mateStatusElement.hidden = !mateSearchStatus || !helpSettings["forced-mate"];
    motifEmpty.hidden = visibleSummaries.length > 0 || !mateStatusElement.hidden;
    renderCapturedPieces();
    movesElement.replaceChildren();
    const history = game.history();
    for (let index = 0; index < history.length; index += 2) {
      const item = document.createElement("li");
      item.textContent = `${history[index]}${history[index + 1] ? ` ${history[index + 1]}` : ""}`;
      movesElement.appendChild(item);
    }
    const turn = isTerminal
      ? "Partita terminata"
      : game.turn() === humanColor
        ? `Tocca a te (${colorName(humanColor)})`
        : `Tocca a Stockfish (${levelSelect.value} ELO)`;
    turnElement.textContent = turn;
    const humanMoveExists = game.history({ verbose: true }).some(
      (move) => move.color === humanColor
    );
    undoButton.disabled = !humanMoveExists || engineSearching;
    confirmButton.hidden = !awaitingConfirmation;
    confirmButton.disabled = engineSearching;
    levelSelect.disabled = engineSearching;
  };

  const terminalMessage = () => {
    if (game.isCheckmate()) {
      return `Scacco matto: ha vinto ${colorName(game.turn() === "w" ? "b" : "w")}.`;
    }
    if (game.isStalemate()) return "Patta per stallo.";
    if (game.isThreefoldRepetition()) return "Patta per triplice ripetizione.";
    if (game.isInsufficientMaterial()) return "Patta per materiale insufficiente.";
    if (game.isDraw()) return "Partita patta.";
    return null;
  };

  const updateGameState = () => {
    const message = terminalMessage();
    if (message) {
      isTerminal = true;
      engineSearching = false;
      statusElement.textContent = message;
    } else if (game.isCheck()) {
      statusElement.textContent = `Scacco al ${colorName(game.turn())}.`;
    }
    render();
  };

  const requestEngineMove = () => {
    if (!engineReady || isTerminal || game.turn() === humanColor) return;
    cancelForcedMateSearch(true);
    awaitingConfirmation = false;
    engineSearching = true;
    selectedSquare = null;
    lastEngineEvaluation = null;
    evaluationElement.textContent = "Valutazione Stockfish: calcolo...";
    render();
    statusElement.textContent = "Stockfish sta calcolando la risposta...";
    engine.postMessage(`position fen ${game.fen()}`);
    engine.postMessage("go movetime 900");
  };

  const makeHumanMove = (from, to) => {
    const options = game.moves({ square: from, verbose: true })
      .filter((move) => move.to === to);
    if (!options.length) return;
    const promotion = options.some((move) => move.promotion)
      ? window.prompt("Promozione: q=donna, r=torre, b=alfiere, n=cavallo", "q")
      : undefined;
    if (options.some((move) => move.promotion) && !["q", "r", "b", "n"].includes(promotion)) {
      selectedSquare = null;
      render();
      return;
    }
    try {
      game.move({ from, to, promotion });
    } catch (error) {
      statusElement.textContent = `Mossa non valida: ${error.message}`;
      return;
    }
    selectedSquare = null;
    lastEngineEvaluation = null;
    const message = terminalMessage();
    if (message) {
      isTerminal = true;
      statusElement.textContent = message;
      evaluationElement.textContent = "Partita terminata: valutazione non disponibile.";
      updateGameState();
      return;
    }
    evaluationElement.textContent = "Valutazione in attesa della conferma della mossa.";
    if (confirmModeCheckbox.checked) {
      awaitingConfirmation = true;
      statusElement.textContent = game.isCheck()
        ? `Hai dato scacco al ${colorName(game.turn())}. Conferma la mossa per avviare Stockfish.`
        : "Mossa giocata. Confermala per avviare Stockfish.";
      render();
      searchForcedMate();
    } else {
      updateGameState();
      if (!isTerminal) requestEngineMove();
    }
  };

  const handleSquareClick = (square) => {
    if (!engineReady || engineSearching || isTerminal || game.turn() !== humanColor) return;
    const clickedPiece = game.get(square);
    if (!selectedSquare) {
      if (clickedPiece?.color === humanColor) {
        selectedSquare = square;
        render();
      }
      return;
    }
    if (clickedPiece?.color === humanColor) {
      selectedSquare = square === selectedSquare ? null : square;
      render();
      return;
    }
    makeHumanMove(selectedSquare, square);
  };

  const startNewGame = () => {
    cancelForcedMateSearch(true);
    gameNumber += 1;
    if (engine) engine.terminate();
    engine = null;
    engineReady = false;
    engineSearching = false;
    awaitingConfirmation = false;
    isTerminal = false;
    selectedSquare = null;
    game = new Chess();
    humanColor = colorSelect.value;
    lastEngineEvaluation = null;
    evaluationElement.textContent = "Valutazione Stockfish: —";
    statusElement.textContent = "Avvio Stockfish WASM...";
    render();

    const worker = new Worker(
      new URL("./stockfish-19-lite-single.js", import.meta.url),
      { name: `blunder-preventer-stockfish-${gameNumber}` }
    );
    engine = worker;
    const generation = gameNumber;
    const options = new Set();
    worker.onerror = (event) => {
      if (generation !== gameNumber) return;
      engineSearching = false;
      statusElement.textContent = `Errore nel motore WASM: ${event.message || "impossibile avviare Stockfish"}`;
      render();
    };
    worker.onmessage = (event) => {
      if (generation !== gameNumber || destroyed) return;
      const line = String(event.data).trim();
      if (line.startsWith("option name ")) {
        const name = line.match(/^option name (.+?) type /)?.[1];
        if (name) options.add(name);
      } else if (line === "uciok") {
        if (!options.has("UCI_LimitStrength") || !options.has("UCI_Elo")) {
          statusElement.textContent = "Questa build di Stockfish non supporta i livelli ELO richiesti.";
          return;
        }
        worker.postMessage("setoption name UCI_LimitStrength value true");
        worker.postMessage(`setoption name UCI_Elo value ${levelSelect.value}`);
        worker.postMessage("setoption name Threads value 1");
        worker.postMessage("ucinewgame");
        worker.postMessage("isready");
      } else if (line === "readyok") {
        engineReady = true;
        statusElement.textContent = "Stockfish pronto.";
        if (humanColor === "b") requestEngineMove();
        else render();
      } else if (line.startsWith("info ")) {
        const score = line.match(/\bscore (cp|mate) (-?\d+)\b/);
        if (score) {
          const scoreForWhite = game.turn() === "w"
            ? Number(score[2])
            : -Number(score[2]);
          if (score[1] === "mate") {
            const side = scoreForWhite > 0 ? "Bianco" : "Nero";
            lastEngineEvaluation = scoreForWhite === 0
              ? "matto."
              : `matto in ${Math.abs(scoreForWhite)} per ${side}.`;
          } else {
            const pawns = (scoreForWhite / 100).toFixed(2).replace(".", ",");
            const signedScore = scoreForWhite > 0 ? `+${pawns}` : pawns;
            const advantage = scoreForWhite > 0
              ? "vantaggio Bianco"
              : scoreForWhite < 0
                ? "vantaggio Nero"
                : "posizione pari";
            lastEngineEvaluation = `${signedScore} (${advantage})`;
          }
          evaluationElement.textContent =
            `Valutazione Stockfish (dal punto di vista del Bianco): ${lastEngineEvaluation}`;
        }
      } else if (line.startsWith("bestmove ")) {
        engineSearching = false;
        const uci = line.split(/\s+/)[1];
        if (!uci || uci === "(none)") {
          updateGameState();
          return;
        }
        try {
          game.move({
            from: uci.slice(0, 2),
            to: uci.slice(2, 4),
            promotion: uci.length > 4 ? uci[4] : undefined,
          });
          updateGameState();
          if (lastEngineEvaluation && !isTerminal) {
            evaluationElement.textContent =
              `Valutazione della posizione prima della mossa Stockfish: ${lastEngineEvaluation}`;
          }
          if (!isTerminal) {
            statusElement.textContent = game.isCheck()
              ? `Scacco al ${colorName(game.turn())}. Tocca a te.`
              : "Tocca a te.";
          }
        } catch (error) {
          statusElement.textContent = `Risposta Stockfish non valida: ${error.message}`;
        }
      }
    };
    worker.postMessage("uci");
  };

  const undoMove = () => {
    const humanTurn = game.turn() === humanColor;
    if (engineSearching || !game.history({ verbose: true }).some(
      (move) => move.color === humanColor
    )) return;
    cancelForcedMateSearch(true);
    game.undo();
    if (humanTurn && game.history().length) game.undo();
    selectedSquare = null;
    awaitingConfirmation = false;
    isTerminal = false;
    lastEngineEvaluation = null;
    evaluationElement.textContent = "Valutazione Stockfish: non aggiornata.";
    statusElement.textContent = "Mossa annullata.";
    render();
  };

  layout.querySelector(".bp-new-game").addEventListener("click", startNewGame);
  confirmButton.addEventListener("click", requestEngineMove);
  undoButton.addEventListener("click", undoMove);
  confirmModeCheckbox.addEventListener("change", () => {
    if (!confirmModeCheckbox.checked && awaitingConfirmation) requestEngineMove();
  });
  levelSelect.addEventListener("change", () => {
    if (engineReady && !engineSearching && !isTerminal) {
      engine.postMessage(`setoption name UCI_Elo value ${levelSelect.value}`);
      statusElement.textContent = `Nuovo livello: ${levelSelect.value} ELO indicativi.`;
      render();
    }
  });
  colorSelect.addEventListener("change", () => {
    statusElement.textContent = "Avvia una nuova partita per applicare il colore scelto.";
  });
  helpCheckboxes.forEach((checkbox) => {
    checkbox.addEventListener("change", () => {
      helpSettings[checkbox.dataset.help] = checkbox.checked;
      if (checkbox.dataset.help === "forced-mate") {
        if (checkbox.checked) searchForcedMate();
        else cancelForcedMateSearch(true);
      }
      render();
    });
  });
  startNewGame();

  return () => {
    destroyed = true;
    cancelForcedMateSearch(true);
    if (engine) engine.terminate();
  };
}
