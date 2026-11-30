"""Streamlit interface for importing, analyzing, and practicing chess mistakes."""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

import chess
import streamlit as st

from blunder_preventer.analysis import AnalysisError, analyze_games
from blunder_preventer.chessboard import render_chessboard, resolve_drag_move
from blunder_preventer.chesscom import ChessComError, fetch_recent_games, validate_username
from blunder_preventer.models import Puzzle
from blunder_preventer.storage import Store

APP_DIR = Path(os.environ.get("BLUNDER_PREVENTER_HOME", Path.home() / ".blunder-preventer"))
DB_PATH = APP_DIR / "study.sqlite3"


def _run_analysis(
    username: str, game_count: int, depth: int, threshold_cp: int, engine_path: str
) -> None:
    status = st.status("Recupero delle partite Chess.com…", expanded=True)
    try:
        games = fetch_recent_games(username, game_count)
        status.write(f"Trovate {len(games)} partite pubbliche.")
        if not games:
            status.update(label="Nessuna partita pubblica trovata", state="complete")
            return
        engine_file = Path(engine_path).expanduser().resolve()
        if not engine_file.is_file():
            raise AnalysisError("Il percorso indicato non corrisponde a un eseguibile Stockfish.")
        engine_signature = f"{engine_file}:{engine_file.stat().st_mtime_ns}"
        with Store(DB_PATH) as store:
            pending_games = [
                game
                for game in games
                if store.needs_analysis(
                    game, username, engine_signature, depth, threshold_cp
                )
            ]
            puzzles = analyze_games(
                pending_games,
                username,
                str(engine_file),
                depth,
                threshold_cp,
                progress=lambda done, total, message: status.write(message),
            )
            puzzles_by_game: dict[str, list[Puzzle]] = {}
            for puzzle in puzzles:
                puzzles_by_game.setdefault(puzzle.game_url, []).append(puzzle)
            for game in pending_games:
                store.save_game_analysis(
                    game,
                    username,
                    engine_signature,
                    depth,
                    threshold_cp,
                    puzzles_by_game.get(game.url, []),
                )
            puzzles_created = len(puzzles)
            analysis_count = len(pending_games)
            total_puzzles = len(store.list_puzzles(username))
        if analysis_count:
            label = (
                f"Completato: {analysis_count} partite analizzate, "
                f"{puzzles_created} nuovi esercizi; {total_puzzles} in archivio."
            )
        else:
            label = (
                f"Le {len(games)} partite erano già aggiornate. "
                f"{total_puzzles} esercizi disponibili."
            )
        status.update(label=label, state="complete")
    except (ChessComError, ValueError, AnalysisError) as exc:
        status.update(label="Analisi non completata", state="error")
        st.error(str(exc))
    except OSError as exc:
        status.update(label="Impossibile salvare i dati", state="error")
        st.error(f"Errore di accesso ai dati locali: {exc}")


def _show_settings() -> str | None:
    st.subheader("Analizza le tue partite")
    with st.form("analysis-settings"):
        username_input = st.text_input("Username Chess.com", key="username")
        game_count = st.number_input("Partite recenti", min_value=1, max_value=100, value=10)
        engine_path = st.text_input(
            "Percorso eseguibile Stockfish",
            value=os.environ.get("STOCKFISH_PATH", ""),
            placeholder=r"C:\...\stockfish.exe",
        )
        col1, col2 = st.columns(2)
        depth = col1.slider("Profondità analisi", min_value=8, max_value=24, value=14)
        threshold = col2.slider(
            "Perdita minima (centipawn)", min_value=100, max_value=500, value=200, step=25
        )
        analyze = st.form_submit_button("Importa e analizza")
    try:
        username = validate_username(username_input) if username_input.strip() else None
    except ValueError as exc:
        st.error(str(exc))
        username = None
    if analyze:
        if not username:
            st.error("Inserisci uno username Chess.com valido.")
        elif not engine_path.strip():
            st.error("Seleziona il percorso dell'eseguibile Stockfish.")
        else:
            _run_analysis(username, int(game_count), depth, threshold, engine_path.strip())
    return username


def _show_puzzle(store: Store, puzzles: list[dict[str, object]]) -> None:
    if not puzzles:
        st.info("Nessun esercizio trovato. Importa e analizza le tue partite per iniziare.")
        return
    labels = [
        f"{'Occasione mancata' if row['category'] == 'missed_win' else 'Errore grave'} · "
        f"{row['white']} – {row['black']} · mossa {row['move_number']}"
        for row in puzzles
    ]
    selected_index = st.selectbox(
        "Scegli un esercizio", range(len(labels)), format_func=labels.__getitem__
    )
    puzzle = puzzles[selected_index]
    board = chess.Board(str(puzzle["fen"]))
    st.caption(
        f"Partita: {puzzle['white']} – {puzzle['black']} · "
        f"{datetime.fromtimestamp(int(puzzle['played_at'])).date()} · "
        f"Risultato: {puzzle['result']}"
    )
    side_to_move = "Bianco" if board.turn else "Nero"
    st.write(f"Muovi il **{side_to_move}**: trascina un pezzo su una casella evidenziata.")
    st.caption(
        "Se un pedone raggiunge l'ultima traversa, scegli il pezzo dal selettore."
    )
    result = render_chessboard(str(puzzle["fen"]), key=f"chessboard-{puzzle['id']}")
    move_data = result.get("move")
    nonce = move_data.get("nonce") if isinstance(move_data, dict) else None
    processed_key = f"processed-move-{puzzle['id']}"
    feedback_key = f"answer-feedback-{puzzle['id']}"
    if nonce and nonce != st.session_state.get(processed_key):
        st.session_state[processed_key] = nonce
        try:
            move = resolve_drag_move(str(puzzle["fen"]), move_data)
            is_correct = move == chess.Move.from_uci(str(puzzle["best_move"]))
            store.save_attempt(str(puzzle["id"]), move.uci(), is_correct)
            st.session_state[feedback_key] = "correct" if is_correct else "incorrect"
        except ValueError as exc:
            st.session_state[feedback_key] = str(exc)

    feedback = st.session_state.get(feedback_key)
    if feedback == "correct":
        st.success("Corretto! Hai trovato la mossa migliore.")
    elif feedback == "incorrect":
        best_move = chess.Move.from_uci(str(puzzle["best_move"]))
        st.error(f"Non è la mossa migliore. La soluzione era **{board.san(best_move)}**.")
    elif isinstance(feedback, str):
        st.warning(feedback)
    if feedback in {"correct", "incorrect"}:
        solution = json.loads(str(puzzle["solution"]))
        st.write("Linea suggerita: " + " ".join(solution))


def main() -> None:
    st.set_page_config(page_title="Blunder Preventer", page_icon="♟", layout="centered")
    st.title("♟ Blunder Preventer")
    st.write("Trasforma gli errori delle tue partite in esercizi personalizzati.")

    username = _show_settings()
    if not username:
        st.info("Inserisci il tuo username Chess.com per vedere gli esercizi salvati.")
        return

    try:
        with Store(DB_PATH) as store:
            puzzles = store.list_puzzles(username)
            st.subheader(f"I tuoi esercizi ({len(puzzles)})")
            _show_puzzle(store, puzzles)
            with st.expander("Dati locali"):
                st.caption(f"Archivio: {DB_PATH}")
                if st.button("Elimina tutte le partite e gli esercizi", type="secondary"):
                    store.delete_user_data(username)
                    st.success("Dati eliminati.")
                    st.rerun()
    except (OSError, ValueError) as exc:
        st.error(f"Impossibile accedere all'archivio locale: {exc}")


if __name__ == "__main__":
    main()
