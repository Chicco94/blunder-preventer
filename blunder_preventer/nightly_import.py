"""Run the scheduled, non-overwriting Chess.com game import."""

from __future__ import annotations

import os
from pathlib import Path

from .analysis import AnalysisError, find_stockfish_executable
from .chesscom import validate_username
from .importer import import_recent_games
from .storage import PERSONAL_ACCOUNT_ID, Store, configured_database_url

APP_DIR = Path(os.environ.get("BLUNDER_PREVENTER_HOME", Path.home() / ".blunder-preventer"))
DB_PATH = APP_DIR / "study.sqlite3"


def main() -> None:
    if not configured_database_url():
        raise RuntimeError("Configura il secret DATABASE_URL per il job automatico.")

    engine_path = find_stockfish_executable()
    if engine_path is None:
        raise AnalysisError("Stockfish non è installato o non è disponibile nel PATH.")

    with Store(DB_PATH, PERSONAL_ACCOUNT_ID, display_name="Proprietario") as store:
        username = store.get_setting("last_username").strip()
        if not username:
            raise RuntimeError(
                "Nessuno username salvato. Esegui prima un'importazione manuale nell'app."
            )
        username = validate_username(username)
        print(f"Recupero delle ultime 10 partite per {username}.")
        result = import_recent_games(
            store,
            username,
            str(engine_path),
            game_count=10,
            depth=14,
            threshold_cp=200,
            progress=print,
        )

    print(
        f"Importazione completata: {result.games_analyzed} partite analizzate, "
        f"{result.games_already_imported} già presenti, "
        f"{result.puzzles_created} nuovi esercizi."
    )


if __name__ == "__main__":
    main()
