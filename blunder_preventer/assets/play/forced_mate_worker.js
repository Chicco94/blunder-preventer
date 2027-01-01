import { Chess } from "./chess.js";

const MAX_NODES = 200000;
const MAX_SEARCH_MS = 3000;

class SearchLimitReached extends Error {}

const solve = (board, attacker, pliesRemaining, state) => {
  if (++state.nodes > MAX_NODES || performance.now() > state.deadline) {
    throw new SearchLimitReached();
  }
  if (board.isCheckmate()) return board.turn() === attacker ? null : [];
  if (pliesRemaining === 0 || board.isDraw()) return null;

  const attackerToMove = board.turn() === attacker;
  let longestLine = null;
  for (const move of board.moves({ verbose: true })) {
    const played = board.move({
      from: move.from,
      to: move.to,
      promotion: move.promotion,
    });
    const continuation = solve(board, attacker, pliesRemaining - 1, state);
    board.undo();

    if (attackerToMove) {
      if (continuation !== null) return [played.san, ...continuation];
    } else {
      if (continuation === null) return null;
      const line = [played.san, ...continuation];
      if (longestLine === null || line.length > longestLine.length) {
        longestLine = line;
      }
    }
  }
  return attackerToMove ? null : longestLine;
};

self.onmessage = ({ data }) => {
  const { fen, history, maxMoves } = data;
  const board = new Chess();
  for (const san of history) board.move(san);
  if (board.fen() !== fen) {
    self.postMessage({ fen, error: "La posizione è cambiata durante la ricerca." });
    return;
  }

  const attacker = board.turn();
  const defenderKing = board.board().flat().find(
    (piece) => piece?.type === "k" && piece.color !== attacker
  );
  const state = {
    deadline: performance.now() + MAX_SEARCH_MS,
    nodes: 0,
  };

  try {
    for (let moves = 1; moves <= maxMoves; moves += 1) {
      const line = solve(board, attacker, moves * 2 - 1, state);
      if (line !== null) {
        self.postMessage({
          fen,
          complete: true,
          found: true,
          mateMoves: Math.ceil(line.length / 2),
          attacker,
          kingSquare: defenderKing?.square,
          line,
          nodes: state.nodes,
        });
        return;
      }
    }
    self.postMessage({ fen, complete: true, found: false, nodes: state.nodes });
  } catch (error) {
    if (!(error instanceof SearchLimitReached)) throw error;
    self.postMessage({ fen, complete: false, found: false, nodes: state.nodes });
  }
};
