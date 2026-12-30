import { Chess } from "./chess.js";

const VALUABLE = new Set(["n", "b", "r", "q"]);
const FORK_TARGETS = new Set(["k", "q", "r"]);
const ATTACKER_VALUES = { k: 10000, q: 900, r: 500 };

const pieceName = (piece, square) => {
  const names = {
    p: "pedone",
    n: "cavallo",
    b: "alfiere",
    r: "torre",
    q: "donna",
    k: "re",
  };
  const color = piece.color === "w" ? "bianco" : "nero";
  return `${names[piece.type]} ${color} in ${square}`;
};
const currentPieces = (position) => position.board().flat().filter(Boolean);

export const analyzePositionMotifs = (position) => {
  const marks = [];
  const arrows = [];
  const summaries = [];
  const seenMarks = new Set();
  const seenArrows = new Set();
  const addMark = (square, kind, label) => {
    const key = `${square}:${kind}`;
    if (!seenMarks.has(key)) {
      marks.push({ square, kind, label });
      seenMarks.add(key);
    }
    if (!summaries.includes(label)) summaries.push(label);
  };
  const addArrow = (from, to, kind) => {
    const key = `${from}:${to}:${kind}`;
    if (!seenArrows.has(key)) {
      arrows.push({ from, to, kind });
      seenArrows.add(key);
    }
  };
  const pieces = currentPieces(position);
  for (const piece of pieces) {
    if (piece.type === "k") continue;
    const king = pieces.find(
      (candidate) => candidate.type === "k" && candidate.color === piece.color
    );
    if (!king) continue;
    const enemyColor = piece.color === "w" ? "b" : "w";
    const kingIsAlreadyAttacked = position.isAttacked(king.square, enemyColor);
    const exposed = new Chess(position.fen());
    exposed.remove(piece.square);
    if (!kingIsAlreadyAttacked && exposed.isAttacked(king.square, enemyColor)) {
      addMark(piece.square, "pin", `Pezzo inchiodato: ${pieceName(piece, piece.square)}`);
    }
  }

  for (const piece of pieces) {
    if (piece.type === "k") continue;
    const attackers = position.attackers(piece.square, piece.color === "w" ? "b" : "w");
    if (!attackers.length) continue;
    const defenders = position.attackers(piece.square, piece.color);
    if (VALUABLE.has(piece.type) && !defenders.length) {
      addMark(piece.square, "hanging", `Pezzo sospeso: ${pieceName(piece, piece.square)}`);
    }
    if (attackers.length > defenders.length) {
      addMark(
        piece.square,
        "attacker-advantage",
        `Attaccanti > difensori su ${pieceName(piece, piece.square)} (${attackers.length} contro ${defenders.length})`
      );
      for (const source of attackers) addArrow(source, piece.square, "attacker");
      for (const source of defenders) addArrow(source, piece.square, "defender");
    }
  }

  for (const color of ["w", "b"]) {
    for (const defender of pieces) {
      if (defender.color !== color || !VALUABLE.has(defender.type)) continue;
      const defendedTargets = pieces.filter((target) =>
        target.color === color &&
        target.square !== defender.square &&
        VALUABLE.has(target.type) &&
        position.isAttacked(target.square, color === "w" ? "b" : "w") &&
        position.attackers(target.square, color).length === 1 &&
        position.attackers(target.square, color)[0] === defender.square
      );
      if (defendedTargets.length >= 2) {
        addMark(
          defender.square,
          "overloaded",
          `Pezzo sovraccarico: ${pieceName(defender, defender.square)} difende ${defendedTargets.length} pezzi attaccati`
        );
        for (const target of defendedTargets) {
          addArrow(defender.square, target.square, "overload");
        }
      }
    }
  }

  for (const move of position.moves({ verbose: true })) {
    const afterMove = new Chess(position.fen());
    afterMove.move({ from: move.from, to: move.to, promotion: move.promotion });
    if (!afterMove.isCheckmate()) continue;
    const king = currentPieces(afterMove).find(
      (piece) => piece.type === "k" && piece.color !== position.turn()
    );
    if (king) {
      addMark(
        king.square,
        "mate-threat",
        `Matto in una mossa per il ${position.turn() === "w" ? "Bianco" : "Nero"}`
      );
    }
    break;
  }

  const forks = [];
  for (const move of position.moves({ verbose: true })) {
    const afterMove = new Chess(position.fen());
    afterMove.move({ from: move.from, to: move.to, promotion: move.promotion });
    const targets = currentPieces(afterMove).filter(
      (piece) =>
        piece.color !== position.turn() &&
        FORK_TARGETS.has(piece.type) &&
        afterMove.isAttacked(piece.square, position.turn())
    );
    if (targets.length >= 2) {
      const score = targets.reduce((sum, target) => sum + ATTACKER_VALUES[target.type], 0);
      forks.push({ score, move, targets });
    }
  }
  if (forks.length) {
    forks.sort((left, right) => right.score - left.score);
    const { move, targets } = forks[0];
    const forkPiece = pieces.find((piece) => piece.square === move.from);
    if (forkPiece) {
      const targetsText = targets.map((piece) => pieceName(piece, piece.square)).join(", ");
      addMark(
        move.to,
        "fork",
        `Minaccia di forchetta con ${pieceName(forkPiece, move.from)}: ${targetsText}`
      );
    }
  }
  return { marks, arrows, summaries };
};
