"""Streamlit interface for importing, analyzing, and practicing chess mistakes."""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

import chess
import streamlit as st

from blunder_preventer.analysis import (
    INACCURACY_THRESHOLD_CP,
    AnalysisError,
    analyze_games,
    classify_mistake,
    find_stockfish_executable,
)
from blunder_preventer.chessboard import render_chessboard, resolve_drag_move
from blunder_preventer.chesscom import ChessComError, fetch_recent_games, validate_username
from blunder_preventer.models import GameRecord, Puzzle
from blunder_preventer.storage import Store, configured_database_url

APP_DIR = Path(os.environ.get("BLUNDER_PREVENTER_HOME", Path.home() / ".blunder-preventer"))
DB_PATH = APP_DIR / "study.sqlite3"
ICON_DIR = (
    Path(__file__).resolve().parent
    / "blunder_preventer"
    / "assets"
    / "brilliance_v2"
    / "svg"
)
ACCOUNT_ID = "single-user"


def _open_store() -> Store:
    return Store(DB_PATH, ACCOUNT_ID, display_name="Proprietario")


def _run_analysis(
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
        with _open_store() as store:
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
                    "L'eseguibile Stockfish rilevato non è più disponibile."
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


def _show_settings() -> str | None:
    st.subheader("Impostazioni di importazione")
    engine_path = find_stockfish_executable()
    if engine_path:
        st.caption(f"Motore Stockfish rilevato: {engine_path.name}")
    else:
        st.error(
            "Stockfish non è installato in questo ambiente. "
            "Verifica l'installazione del motore o STOCKFISH_PATH."
        )
    try:
        with _open_store() as store:
            st.session_state.setdefault("username", store.get_setting("last_username"))
    except OSError as exc:
        st.error(f"Impossibile accedere al database: {exc}")
        return None
    with st.form("analysis-settings"):
        username_input = st.text_input("Username Chess.com", key="username")
        game_count = st.number_input("Partite recenti", min_value=1, max_value=100, value=10)
        col1, col2 = st.columns(2)
        depth = col1.slider("Profondità analisi", min_value=8, max_value=24, value=14)
        threshold = col2.slider(
            "Perdita minima (centipawn)",
            min_value=50,
            max_value=500,
            value=200,
            step=25,
            help=(
                "Classificazione: errore lieve da 50 cp, errore da 100 cp, "
                "errore grave da 200 cp."
            ),
        )
        force_import = st.checkbox(
            "Forza import partite già a DB",
            value=False,
            help="Rianalizza anche le partite già presenti nel database.",
        )
        analyze = st.form_submit_button(
            "Importa e analizza",
            disabled=engine_path is None,
        )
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
        elif engine_path is None:
            st.error("Stockfish non è disponibile.")
        else:
            try:
                with _open_store() as store:
                    store.set_setting("last_username", username)
            except OSError as exc:
                st.error(f"Impossibile accedere al database: {exc}")
                return username
            _run_analysis(
                username,
                int(game_count),
                depth,
                threshold,
                str(engine_path),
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
    solution_status = (
        " · 👁️ Soluzione mostrata"
        if puzzle.get("solution_revealed") == 1
        else ""
    )
    opponent = puzzle["black"] if str(puzzle["side_to_move"]) == "white" else puzzle["white"]
    return f"{status}{solution_status} · vs {opponent} · mossa {puzzle['move_number']}"


def _feedback_for_status(status: str) -> str | None:
    return {
        "resolved": "success",
        "review_2": "error",
        "review_1": "warning",
    }.get(status)


def _move_category(puzzle: dict[str, object]) -> str:
    return classify_mistake(
        int(puzzle["best_score_cp"]),
        int(puzzle["played_score_cp"]),
        INACCURACY_THRESHOLD_CP,
    ) or str(puzzle["category"])


_CATEGORY_LABELS = {
    "missed_win": ("missed_win.svg", "Occasione mancata"),
    "blunder": ("blunder.svg", "Errore grave"),
    "mistake": ("mistake.svg", "Errore"),
    "inaccuracy": ("inaccuracy.svg", "Errore lieve"),
}

_ERROR_TYPE_LABELS = {
    "opening": "Errore di apertura",
    "tactical": "Errore tattico",
    "positional": "Errore posizionale",
    "endgame": "Errore in fase finale",
    "unclassified": "Non classificato",
}


def _visible_puzzles(
    puzzles: list[dict[str, object]],
    show_solved: bool = False,
    error_types: set[str] | None = None,
) -> list[dict[str, object]]:
    return [
        puzzle
        for puzzle in puzzles
        if (show_solved or puzzle["review_status"] != "resolved")
        and (
            error_types is None
            or str(puzzle.get("error_type") or "unclassified") in error_types
        )
    ]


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


def _puzzle_solution_moves(puzzle: dict[str, object]) -> list[chess.Move]:
    try:
        solution = json.loads(str(puzzle["solution"]))
    except json.JSONDecodeError as exc:
        raise ValueError("La linea della soluzione salvata non è valida.") from exc
    if not isinstance(solution, list):
        raise ValueError("La linea della soluzione salvata non è valida.")

    board = chess.Board(str(puzzle["fen"]))
    moves: list[chess.Move] = []
    for san in solution[:4]:
        if not isinstance(san, str):
            raise ValueError("La linea della soluzione salvata non è valida.")
        try:
            move = board.parse_san(san)
        except ValueError as exc:
            raise ValueError("La linea della soluzione salvata non è legale.") from exc
        moves.append(move)
        board.push(move)
    if not moves or moves[0].uci() != str(puzzle["best_move"]):
        raise ValueError("La linea della soluzione non inizia con la mossa migliore.")
    return moves


def _save_user_arrows(puzzle_id: str) -> None:
    component_state = st.session_state.get(f"chessboard-{puzzle_id}", {})
    if not isinstance(component_state, dict):
        raise ValueError("Lo stato delle frecce personalizzate non è valido.")
    arrows = component_state.get("user_arrows", [])
    if not isinstance(arrows, list):
        raise ValueError("Lo stato delle frecce personalizzate non è valido.")
    arrows_by_puzzle = st.session_state.setdefault("board-user-arrows", {})
    if not isinstance(arrows_by_puzzle, dict):
        raise ValueError("Lo stato delle frecce personalizzate non è valido.")
    arrows_by_puzzle[puzzle_id] = arrows


def _show_puzzle(
    store: Store,
    puzzle: dict[str, object],
    puzzles: list[dict[str, object]],
    show_played_move_arrow: bool = False,
    feedback: str | None = None,
    show_opponent_move_arrow: bool = False,
    show_opponent_reply_arrow: bool = False,
    user_arrows_enabled: bool = True,
) -> None:
    puzzle_id = str(puzzle["id"])
    solution_active = st.session_state.get("show-solution-puzzle") == puzzle_id
    show_column, next_column = st.columns(2)
    with show_column:
        if solution_active:
            if st.button("Torna all'esercizio", key=f"hide-solution-{puzzle_id}"):
                st.session_state.pop("show-solution-puzzle", None)
                st.rerun()
        elif st.button("Mostra soluzione", key=f"show-solution-{puzzle_id}"):
            try:
                _puzzle_solution_moves(puzzle)
                store.mark_solution_revealed(puzzle_id)
                st.session_state["show-solution-puzzle"] = puzzle_id
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))
    next_puzzle_id = _next_pending_puzzle_id(
        puzzles, puzzle_id, str(puzzle["review_status"])
    )
    with next_column:
        if st.button(
            "Prossimo esercizio",
            key=f"next-puzzle-{puzzle_id}",
            disabled=next_puzzle_id in {None, puzzle_id},
        ):
            if next_puzzle_id:
                st.session_state["next-puzzle-id"] = next_puzzle_id
                st.session_state.pop("show-solution-puzzle", None)
                st.rerun()

    solution_moves = _puzzle_solution_moves(puzzle) if solution_active else None
    board = chess.Board(str(puzzle["fen"]))
    played_move = chess.Move.from_uci(str(puzzle["played_move"]))
    opponent_move_value = puzzle.get("opponent_move")
    opponent_move = (
        chess.Move.from_uci(str(opponent_move_value))
        if opponent_move_value and show_opponent_move_arrow
        else None
    )
    opponent_reply_value = puzzle.get("opponent_reply")
    opponent_reply = (
        chess.Move.from_uci(str(opponent_reply_value))
        if opponent_reply_value and show_opponent_reply_arrow
        else None
    )
    board_key = f"chessboard-{puzzle['id']}"
    arrows_by_puzzle = st.session_state.setdefault("board-user-arrows", {})
    if not isinstance(arrows_by_puzzle, dict):
        raise ValueError("Lo stato delle frecce personalizzate non è valido.")
    user_arrows = arrows_by_puzzle.get(str(puzzle["id"]), [])
    board_column, evaluation_column = st.columns(
        [3, 1],
        gap="medium",
        vertical_alignment="top",
    )
    with board_column:
        result = render_chessboard(
            str(puzzle["fen"]),
            key=board_key,
            move_arrow=played_move if show_played_move_arrow else None,
            opponent_move_arrow=opponent_move,
            opponent_reply_arrow=opponent_reply,
            user_arrows=user_arrows,
            user_arrows_enabled=user_arrows_enabled,
            on_user_arrows_change=lambda: _save_user_arrows(str(puzzle["id"])),
            solution_moves=solution_moves,
            solution_active=solution_active,
            feedback=feedback,
        )
        if user_arrows_enabled:
            st.caption(
                "Clic destro e trascinamento per disegnare una freccia viola; "
                "ripeti sulla stessa freccia per rimuoverla."
            )
    played_score_cp = int(puzzle["played_score_cp"])
    best_score_cp = int(puzzle["best_score_cp"])
    regret_cp = int(puzzle["regret_cp"])
    category = _move_category(puzzle)
    category_icon, category_label = _CATEGORY_LABELS.get(category, ("mistake.svg", "Errore"))
    error_type = str(puzzle.get("error_type") or "unclassified")
    error_type_label = _ERROR_TYPE_LABELS.get(error_type, _ERROR_TYPE_LABELS["unclassified"])
    with evaluation_column:
        category_icon_column, category_metric_column = st.columns(
            [1, 5],
            gap="small",
            vertical_alignment="center",
        )
        category_icon_column.image(
            ICON_DIR / category_icon,
            width=22,
            alt=category_label,
        )
        category_metric_column.metric(
            category_label,
            f"{played_score_cp:+d} cp",
            delta=f"-{regret_cp} cp",
            delta_color="inverse",
            help=f"Valutazione della mossa giocata: {category_label.lower()}.",
        )
        best_icon_column, best_metric_column = st.columns(
            [1, 5],
            gap="small",
            vertical_alignment="center",
        )
        best_icon_column.image(
            ICON_DIR / "best.svg",
            width=22,
            alt="Mossa migliore",
        )
        best_metric_column.metric(
            "Mossa migliore",
            f"{best_score_cp:+d} cp",
            delta=f"+{regret_cp} cp",
            help="Valutazione della mossa migliore secondo Stockfish.",
        )
        st.caption(f"Tipo di errore: {error_type_label}")
    with st.expander("Informazioni partita", expanded=False):
        st.write(f"**Partita:** {puzzle['white']} – {puzzle['black']}")
        st.write(
            f"**Data:** {datetime.fromtimestamp(int(puzzle['played_at'])).date()} · "
            f"**Risultato:** {puzzle['result']} · "
            f"**Mossa:** {puzzle['move_number']}"
        )
        st.write(
            f"**Errore:** {category_label} · "
            f"**Mossa giocata:** {board.san(played_move)}"
        )
        if puzzle["game_url"]:
            st.link_button("Apri la partita su Chess.com", str(puzzle["game_url"]))
    move_data = result.get("move")
    nonce = move_data.get("nonce") if isinstance(move_data, dict) else None
    processed_key = f"processed-move-{puzzle['id']}"
    if not solution_active and nonce and nonce != st.session_state.get(processed_key):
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


def _show_study() -> None:
    try:
        with _open_store() as store:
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
                stored_show_opponent_move = (
                    store.get_setting("show_opponent_move_arrow", "false") == "true"
                )
                st.session_state.setdefault(
                    "show-opponent-move-arrow", stored_show_opponent_move
                )
                show_opponent_move_arrow = st.checkbox(
                    "Mostra la mossa precedente dell'avversario",
                    key="show-opponent-move-arrow",
                    help=(
                        "Disegna in arancione la mossa dell'avversario che ha preceduto "
                        "l'esercizio."
                    ),
                )
                store.set_setting(
                    "show_opponent_move_arrow", str(show_opponent_move_arrow).lower()
                )
                stored_show_opponent_reply = (
                    store.get_setting("show_opponent_reply_arrow", "false") == "true"
                )
                st.session_state.setdefault(
                    "show-opponent-reply-arrow", stored_show_opponent_reply
                )
                show_opponent_reply_arrow = st.checkbox(
                    "Mostra la risposta successiva dell'avversario",
                    key="show-opponent-reply-arrow",
                    help=(
                        "Disegna in blu la mossa dell'avversario giocata dopo la tua "
                        "nella partita originale."
                    ),
                )
                store.set_setting(
                    "show_opponent_reply_arrow",
                    str(show_opponent_reply_arrow).lower(),
                )
                user_arrows_enabled = (
                    store.get_setting("enable_user_arrows", "true") == "true"
                )
                st.session_state.setdefault(
                    "enable-user-arrows", user_arrows_enabled
                )
                user_arrows_enabled = st.checkbox(
                    "Abilita frecce viola con il tasto destro",
                    key="enable-user-arrows",
                    help=(
                        "Trascina con il tasto destro da una casella all'altra. "
                        "Ripeti la freccia per rimuoverla."
                    ),
                )
                store.set_setting(
                    "enable_user_arrows", str(user_arrows_enabled).lower()
                )
            puzzles = store.list_puzzles(str(username))
            selected_error_types = st.sidebar.multiselect(
                "Filtra per tipo di errore",
                options=list(_ERROR_TYPE_LABELS),
                format_func=lambda error_type: _ERROR_TYPE_LABELS[error_type],
                key="error-type-filter",
                placeholder="Tutti i tipi",
            )
            show_solved = st.sidebar.checkbox(
                "Mostra anche i risolti", value=False, key="show-solved"
            )
            error_type_filter = set(selected_error_types) or None
            visible = _visible_puzzles(puzzles, show_solved, error_type_filter)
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
                        show_opponent_move_arrow,
                        show_opponent_reply_arrow,
                        user_arrows_enabled,
                    )
                matching_puzzles = _visible_puzzles(
                    puzzles, show_solved=True, error_types=error_type_filter
                )
                if not matching_puzzles:
                    st.sidebar.info("Nessun esercizio corrisponde al filtro selezionato.")
                    st.info("Modifica il filtro per visualizzare altri esercizi.")
                else:
                    st.sidebar.success("Tutti gli esercizi corrispondenti sono risolti.")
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
                    visible,
                    show_played_move_arrow,
                    feedback,
                    show_opponent_move_arrow,
                    show_opponent_reply_arrow,
                    user_arrows_enabled,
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
    _show_study()


def import_page() -> None:
    st.write("Recupera le partite Chess.com e crea esercizi con Stockfish.")
    _show_settings()


def main() -> None:
    st.set_page_config(page_title="Blunder Preventer", page_icon="♟", layout="wide")
    st.markdown(
        """
        <style>
        div[data-testid="stPageLink"] a {
            min-height: 1.35rem;
            padding: 0.1rem 0.25rem;
        }
        div[data-testid="stPageLink"] p {
            font-size: 0.78rem;
            line-height: 1.1;
        }
        [data-testid="stMetric"] {
            padding: 0;
        }
        [data-testid="stMetricLabel"] {
            font-size: 0.58rem !important;
            line-height: 1.15;
        }
        [data-testid="stMetricValue"] {
            font-size: 1rem !important;
            line-height: 1.2;
        }
        [data-testid="stMetricDelta"] {
            font-size: 0.58rem !important;
            line-height: 1.15;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
    if not configured_database_url():
        st.error(
            "DATABASE_URL non configurata. Impostala nei Secrets di Streamlit "
            "o come variabile d'ambiente."
        )
        st.stop()
    st.sidebar.caption("Uso personale: limita l'accesso nelle impostazioni dell'hosting.")
    studio = st.Page(study_page, title="Studio", icon="♟", default=True)
    importer = st.Page(import_page, title="Importa partite", icon="📥")
    current_page = st.navigation([studio, importer], position="hidden")
    st.sidebar.page_link(studio, label="Studio", icon="♟")
    st.sidebar.page_link(importer, label="Importa partite", icon="📥")
    st.sidebar.divider()
    current_page.run()


if __name__ == "__main__":
    main()
