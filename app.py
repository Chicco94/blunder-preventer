"""Streamlit interface for importing, analyzing, and practicing chess mistakes."""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

import chess
import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError

from blunder_preventer.analysis import AnalysisError, analyze_games
from blunder_preventer.auth import (
    AuthenticatedUser,
    AuthenticationError,
    authenticated_user,
)
from blunder_preventer.chessboard import render_chessboard, resolve_drag_move
from blunder_preventer.chesscom import ChessComError, fetch_recent_games, validate_username
from blunder_preventer.models import GameRecord, Puzzle
from blunder_preventer.storage import Store

APP_DIR = Path(os.environ.get("BLUNDER_PREVENTER_HOME", Path.home() / ".blunder-preventer"))
DB_PATH = APP_DIR / "study.sqlite3"


def _run_analysis(
    account: AuthenticatedUser,
    username: str,
    game_count: int,
    depth: int,
    threshold_cp: int,
    engine_path: str,
    force_import: bool,
) -> None:
    status = st.status("Recupero delle partite Chess.com…", expanded=True)
    try:
        games = fetch_recent_games(username, game_count)
        status.write(f"Trovate {len(games)} partite pubbliche.")
        if not games:
            status.update(label="Nessuna partita pubblica trovata", state="complete")
            return
        with Store(DB_PATH, account.account_id, account.email, account.display_name) as store:
            already_imported = [
                game for game in games if store.has_game(username, game.url)
            ]
            games_to_import = _games_to_import(store, username, games, force_import)
            if not games_to_import:
                status.update(
                    label=(
                        f"Nessuna nuova partita: {len(already_imported)} già presenti "
                        "nel database. Attiva «Forza import partite già a DB» per rianalizzarle."
                    ),
                    state="complete",
                )
                return

            engine_file = Path(engine_path).expanduser().resolve()
            if not engine_file.is_file():
                raise AnalysisError(
                    "Il percorso indicato non corrisponde a un eseguibile Stockfish."
                )
            engine_signature = f"{engine_file}:{engine_file.stat().st_mtime_ns}"
            pending_games = (
                games_to_import
                if force_import
                else [
                    game
                    for game in games_to_import
                    if store.needs_analysis(
                        game, username, engine_signature, depth, threshold_cp
                    )
                ]
            )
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
        if not analysis_count:
            label = (
                f"Nessuna nuova analisi necessaria; {len(already_imported)} "
                "partite già presenti e "
                f"{total_puzzles} esercizi disponibili."
            )
        elif force_import:
            label = (
                f"Completato: {analysis_count} partite analizzate "
                f"({len(already_imported)} già presenti incluse), "
                f"{puzzles_created} esercizi individuati; {total_puzzles} in archivio."
            )
        else:
            label = (
                f"Completato: {analysis_count} nuove partite analizzate, "
                f"{len(already_imported)} già presenti saltate, "
                f"{puzzles_created} esercizi individuati; {total_puzzles} in archivio."
            )
        status.update(label=label, state="complete")
    except (ChessComError, ValueError, AnalysisError) as exc:
        status.update(label="Analisi non completata", state="error")
        st.error(str(exc))
    except OSError as exc:
        status.update(label="Impossibile salvare i dati", state="error")
        st.error(f"Errore di accesso al database: {exc}")


def _show_settings(account: AuthenticatedUser) -> str | None:
    st.subheader("Impostazioni di importazione")
    try:
        with Store(DB_PATH, account.account_id, account.email, account.display_name) as store:
            st.session_state.setdefault("username", store.get_setting("last_username"))
            st.session_state.setdefault(
                "stockfish-path",
                store.get_setting("stockfish_path", os.environ.get("STOCKFISH_PATH", "")),
            )
    except OSError as exc:
        st.error(f"Impossibile accedere al database: {exc}")
        return None
    with st.form("analysis-settings"):
        username_input = st.text_input("Username Chess.com", key="username")
        game_count = st.number_input("Partite recenti", min_value=1, max_value=100, value=10)
        engine_path = st.text_input("Percorso eseguibile Stockfish", key="stockfish-path")
        col1, col2 = st.columns(2)
        depth = col1.slider("Profondità analisi", min_value=8, max_value=24, value=14)
        threshold = col2.slider(
            "Perdita minima (centipawn)", min_value=100, max_value=500, value=200, step=25
        )
        force_import = st.checkbox(
            "Forza import partite già a DB",
            value=False,
            help="Rianalizza anche le partite già presenti nel database.",
        )
        analyze = st.form_submit_button("Importa e analizza")
    try:
        username = validate_username(username_input) if username_input.strip() else None
    except ValueError as exc:
        st.error(str(exc))
        username = None
    if username:
        st.session_state["active-username"] = username
    if analyze:
        if not username:
            st.error("Inserisci uno username Chess.com valido.")
        elif not engine_path.strip():
            st.error("Seleziona il percorso dell'eseguibile Stockfish.")
        else:
            try:
                with Store(
                    DB_PATH, account.account_id, account.email, account.display_name
                ) as store:
                    store.set_setting("last_username", username)
                    store.set_setting("stockfish_path", engine_path.strip())
            except OSError as exc:
                st.error(f"Impossibile accedere al database: {exc}")
                return username
            _run_analysis(
                account,
                username,
                int(game_count),
                depth,
                threshold,
                engine_path.strip(),
                force_import,
            )
    return username


def _games_to_import(
    store: Store,
    username: str,
    games: list[GameRecord],
    force_import: bool,
) -> list[GameRecord]:
    if force_import:
        return games
    return [game for game in games if not store.has_game(username, game.url)]


def _puzzle_label(puzzle: dict[str, object]) -> str:
    review_status = str(puzzle["review_status"])
    status = {
        "review_2": "❌",
        "review_1": "⚠️",
        "resolved": "✅",
    }.get(review_status, Store.REVIEW_LABELS[review_status])
    opponent = puzzle["black"] if str(puzzle["side_to_move"]) == "white" else puzzle["white"]
    return f"{status} · vs {opponent} · mossa {puzzle['move_number']}"


def _feedback_for_status(status: str) -> str | None:
    return {
        "resolved": "success",
        "review_2": "error",
        "review_1": "warning",
    }.get(status)


def _visible_puzzles(
    puzzles: list[dict[str, object]], show_solved: bool = False
) -> list[dict[str, object]]:
    if show_solved:
        return puzzles
    return [puzzle for puzzle in puzzles if puzzle["review_status"] != "resolved"]


def _next_pending_puzzle_id(
    puzzles: list[dict[str, object]], current_id: str, next_status: str
) -> str | None:
    ordered_ids = [str(puzzle["id"]) for puzzle in puzzles]
    current_index = ordered_ids.index(current_id)
    for offset in range(1, len(ordered_ids)):
        candidate = puzzles[(current_index + offset) % len(ordered_ids)]
        if candidate["review_status"] != "resolved":
            return str(candidate["id"])
    return current_id if next_status != "resolved" else None


def _show_puzzle(
    store: Store,
    puzzle: dict[str, object],
    puzzles: list[dict[str, object]],
    show_played_move_arrow: bool = False,
    feedback: str | None = None,
) -> None:
    board = chess.Board(str(puzzle["fen"]))
    played_move = chess.Move.from_uci(str(puzzle["played_move"]))
    result = render_chessboard(
        str(puzzle["fen"]),
        key=f"chessboard-{puzzle['id']}",
        move_arrow=played_move if show_played_move_arrow else None,
        feedback=feedback,
    )
    played_score_cp = int(puzzle["played_score_cp"])
    best_score_cp = int(puzzle["best_score_cp"])
    regret_cp = int(puzzle["regret_cp"])
    score_columns = st.columns(2)
    score_columns[0].metric(
        "Valutazione della mossa giocata",
        f"{played_score_cp:+d} cp",
        delta=f"-{regret_cp} cp rispetto alla migliore",
        delta_color="inverse",
    )
    score_columns[1].metric(
        "Valutazione della mossa migliore",
        f"{best_score_cp:+d} cp",
        delta=f"+{regret_cp} cp rispetto alla giocata",
    )
    st.caption("Valutazioni Stockfish dal punto di vista del giocatore al tratto.")
    with st.expander("Informazioni partita", expanded=False):
        st.write(f"**Partita:** {puzzle['white']} – {puzzle['black']}")
        st.write(
            f"**Data:** {datetime.fromtimestamp(int(puzzle['played_at'])).date()} · "
            f"**Risultato:** {puzzle['result']} · "
            f"**Mossa:** {puzzle['move_number']}"
        )
        st.write(
            f"**Errore:** "
            f"{'Occasione mancata' if puzzle['category'] == 'missed_win' else 'Errore grave'} · "
            f"**Mossa giocata:** {board.san(played_move)}"
        )
        if puzzle["game_url"]:
            st.link_button("Apri la partita su Chess.com", str(puzzle["game_url"]))
    move_data = result.get("move")
    nonce = move_data.get("nonce") if isinstance(move_data, dict) else None
    processed_key = f"processed-move-{puzzle['id']}"
    if nonce and nonce != st.session_state.get(processed_key):
        st.session_state[processed_key] = nonce
        try:
            move = resolve_drag_move(str(puzzle["fen"]), move_data)
            is_correct = move == chess.Move.from_uci(str(puzzle["best_move"]))
            new_status = store.save_attempt(str(puzzle["id"]), move.uci(), is_correct)
            st.session_state["study-flash"] = {
                "puzzle_id": str(puzzle["id"]),
                "correct": is_correct,
                "status": new_status,
            }
            st.session_state["next-puzzle-id"] = _next_pending_puzzle_id(
                puzzles, str(puzzle["id"]), new_status
            )
            st.rerun()
        except ValueError as exc:
            st.error(str(exc))


def _show_study(account: AuthenticatedUser) -> None:
    st.title("Studio")
    try:
        with Store(DB_PATH, account.account_id, account.email, account.display_name) as store:
            username = st.session_state.get("active-username") or store.get_setting(
                "last_username"
            )
            if not username:
                st.info(
                    "Per iniziare, apri **Importa partite** e inserisci il tuo username Chess.com."
                )
                return
            st.session_state["active-username"] = username
            stored_show_solution = store.get_setting("show_best_move", "false") == "true"
            st.sidebar.title("Esercizi")
            with st.sidebar.expander("Preferenze"):
                st.session_state.setdefault("show-best-move", stored_show_solution)
                show_best_move = st.checkbox(
                    "Mostra la mossa migliore dopo la risposta",
                    key="show-best-move",
                    help="Disattivata per non rivelare la soluzione dopo ogni tentativo.",
                )
                store.set_setting("show_best_move", str(show_best_move).lower())
                stored_show_played_move = (
                    store.get_setting("show_played_move_arrow", "false") == "true"
                )
                st.session_state.setdefault(
                    "show-played-move-arrow", stored_show_played_move
                )
                show_played_move_arrow = st.checkbox(
                    "Mostra la freccia della mossa giocata",
                    key="show-played-move-arrow",
                    help=(
                        "Disegna in rosso sulla scacchiera la mossa fatta "
                        "nella partita originale."
                    ),
                )
                store.set_setting(
                    "show_played_move_arrow", str(show_played_move_arrow).lower()
                )
            puzzles = store.list_puzzles(str(username))
            show_solved = st.sidebar.checkbox(
                "Mostra anche i risolti", value=False, key="show-solved"
            )
            visible = _visible_puzzles(puzzles, show_solved)
            statuses = {
                status: sum(1 for puzzle in puzzles if puzzle["review_status"] == status)
                for status in Store.REVIEW_LABELS
            }
            st.sidebar.caption(
                f"Da risolvere: {statuses['new']} · "
                f"Ripasso: {statuses['review_2'] + statuses['review_1']} · "
                f"Risolti: {statuses['resolved']}"
            )
            queued_id = st.session_state.pop("next-puzzle-id", None)
            flash = st.session_state.pop("study-flash", None)
            flash_puzzle = None
            feedback = None
            if isinstance(flash, dict):
                flash_puzzle = next(
                    puzzle
                    for puzzle in puzzles
                    if str(puzzle["id"]) == str(flash["puzzle_id"])
                )
                feedback = _feedback_for_status(str(flash["status"]))
                if show_best_move:
                    previous_board = chess.Board(str(flash_puzzle["fen"]))
                    best_move = chess.Move.from_uci(str(flash_puzzle["best_move"]))
                    st.write(f"La mossa migliore era **{previous_board.san(best_move)}**.")
                    solution = json.loads(str(flash_puzzle["solution"]))
                    st.write("Linea suggerita: " + " ".join(solution))

            if not puzzles:
                st.sidebar.info("Non ci sono ancora esercizi.")
                st.info("Importa le tue partite per creare i primi esercizi.")
            elif not visible:
                if flash_puzzle and feedback:
                    _show_puzzle(
                        store,
                        flash_puzzle,
                        puzzles,
                        show_played_move_arrow,
                        feedback,
                    )
                st.sidebar.success("Tutti gli esercizi sono risolti.")
                st.success("Ottimo lavoro! Non hai esercizi da risolvere.")
            else:
                visible_ids = [str(puzzle["id"]) for puzzle in visible]
                if queued_id in visible_ids:
                    st.session_state["puzzle-selector"] = queued_id
                elif st.session_state.get("puzzle-selector") not in visible_ids:
                    st.session_state["puzzle-selector"] = visible_ids[0]
                selected_id = st.sidebar.radio(
                    "Posizioni",
                    visible_ids,
                    format_func=lambda puzzle_id: _puzzle_label(
                        next(puzzle for puzzle in visible if str(puzzle["id"]) == puzzle_id)
                    ),
                    key="puzzle-selector",
                    label_visibility="collapsed",
                )
                selected_puzzle = next(
                    puzzle for puzzle in visible if str(puzzle["id"]) == selected_id
                )
                _show_puzzle(
                    store,
                    selected_puzzle,
                    puzzles,
                    show_played_move_arrow,
                    feedback,
                )

            with st.sidebar.expander("Dati account"):
                location = (
                    "PostgreSQL (DATABASE_URL)"
                    if store.backend == "postgres"
                    else str(DB_PATH)
                )
                st.caption(f"Archivio: {location}")
                if st.button(
                    "Elimina tutte le partite e gli esercizi",
                    type="secondary",
                    key="delete-user-data",
                ):
                    store.delete_user_data(str(username))
                    st.session_state.pop("puzzle-selector", None)
                    st.session_state.pop("next-puzzle-id", None)
                    st.session_state.pop("study-flash", None)
                    st.success("Dati eliminati.")
                    st.rerun()
    except (OSError, ValueError) as exc:
        st.error(f"Impossibile accedere al database: {exc}")


def study_page() -> None:
    _show_study(_current_authenticated_user())


def import_page() -> None:
    st.title("Importa partite")
    st.write("Recupera le partite Chess.com e crea esercizi con Stockfish.")
    _show_settings(_current_authenticated_user())


def _current_authenticated_user() -> AuthenticatedUser:
    try:
        return authenticated_user(
            dict(st.user),
            os.environ.get("ALLOWED_EMAILS", ""),
            bool(getattr(st.user, "is_logged_in", False)),
        )
    except AuthenticationError as exc:
        st.error(str(exc))
        st.stop()


def _oidc_is_configured() -> bool:
    try:
        auth_config = st.secrets["auth"]
    except (KeyError, StreamlitSecretNotFoundError):
        return False
    return all(
        auth_config.get(key)
        for key in (
            "redirect_uri",
            "cookie_secret",
            "client_id",
            "client_secret",
            "server_metadata_url",
        )
    )


def main() -> None:
    st.set_page_config(page_title="Blunder Preventer", page_icon="♟", layout="wide")
    if not os.environ.get("DATABASE_URL", "").strip():
        st.error(
            "DATABASE_URL non configurata. Per accedere, collega l'app al database PostgreSQL."
        )
        st.stop()
    if not any(
        email.strip() for email in os.environ.get("ALLOWED_EMAILS", "").split(",")
    ):
        st.error("ALLOWED_EMAILS non configurata: l'accesso resta disabilitato.")
        st.stop()
    if not bool(getattr(st.user, "is_logged_in", False)):
        st.title("Blunder Preventer")
        if _oidc_is_configured():
            st.button("Accedi con Google", on_click=st.login)
        else:
            st.error(
                "Configurazione Google mancante. Imposta i parametri [auth] in "
                ".streamlit/secrets.toml."
            )
        st.stop()
    account = _current_authenticated_user()
    st.sidebar.caption(f"Accesso: {account.email}")
    st.sidebar.button("Esci", on_click=st.logout)
    studio = st.Page(study_page, title="Studio", icon="♟", default=True)
    importer = st.Page(import_page, title="Importa partite", icon="📥")
    current_page = st.navigation([studio, importer], position="hidden")
    nav_columns = st.columns(2)
    nav_columns[0].page_link(studio, label="Studio", icon="♟")
    nav_columns[1].page_link(importer, label="Importa partite", icon="📥")
    st.divider()
    current_page.run()


if __name__ == "__main__":
    main()
