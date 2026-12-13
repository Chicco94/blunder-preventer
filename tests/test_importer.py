from __future__ import annotations

from blunder_preventer.importer import import_recent_games
from blunder_preventer.models import GameRecord
from blunder_preventer.storage import Store


def test_import_recent_games_skips_existing_games_without_overwriting_them(
    tmp_path, monkeypatch
) -> None:
    existing = GameRecord("existing", "old pgn", "Alice", "Bob", 1, "rapid", "win")
    new = GameRecord("new", "new pgn", "Alice", "Bob", 2, "rapid", "win")
    engine = tmp_path / "stockfish"
    engine.write_text("engine", encoding="utf-8")
    analyzed: list[GameRecord] = []
    monkeypatch.setattr(
        "blunder_preventer.importer.fetch_recent_games",
        lambda username, count: [
            GameRecord("existing", "updated pgn", "Alice", "Bob", 1, "rapid", "win"),
            new,
        ],
    )

    def fake_analyze(games, username, engine_path, depth, threshold_cp, progress=None):
        analyzed.extend(games)
        return []

    monkeypatch.setattr("blunder_preventer.importer.analyze_games", fake_analyze)
    with Store(tmp_path / "study.sqlite3", "account-a") as store:
        store.save_game_analysis(existing, "Alice", "previous-engine", 12, 200, [])

        result = import_recent_games(store, "Alice", str(engine))

        assert result.games_found == 2
        assert result.games_already_imported == 1
        assert result.games_selected == 1
        assert result.games_analyzed == 1
        assert analyzed == [new]
        assert store.has_game("Alice", "new")
        saved = store._execute(
            "SELECT pgn FROM account_games WHERE account_id = ? AND url = ?",
            ("account-a", "existing"),
        ).fetchone()
        assert saved["pgn"] == "old pgn"


def test_import_recent_games_returns_without_running_engine_when_everything_exists(
    tmp_path, monkeypatch
) -> None:
    existing = GameRecord("existing", "pgn", "Alice", "Bob", 1, "rapid", "win")
    monkeypatch.setattr(
        "blunder_preventer.importer.fetch_recent_games",
        lambda username, count: [existing],
    )
    monkeypatch.setattr(
        "blunder_preventer.importer.analyze_games",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("unexpected analysis")),
    )
    engine = tmp_path / "stockfish"
    engine.write_text("engine", encoding="utf-8")
    with Store(tmp_path / "study.sqlite3", "account-a") as store:
        store.save_game_analysis(existing, "Alice", "previous-engine", 12, 200, [])

        result = import_recent_games(store, "Alice", str(engine))

    assert result.games_already_imported == 1
    assert result.games_selected == 0
    assert result.games_analyzed == 0


def test_import_recent_games_does_not_overwrite_a_game_added_during_analysis(
    tmp_path, monkeypatch
) -> None:
    game = GameRecord("game", "fetched pgn", "Alice", "Bob", 1, "rapid", "win")
    engine = tmp_path / "stockfish"
    engine.write_text("engine", encoding="utf-8")
    monkeypatch.setattr(
        "blunder_preventer.importer.fetch_recent_games",
        lambda username, count: [game],
    )

    def fake_analyze(games, username, engine_path, depth, threshold_cp, progress=None):
        concurrent_import = GameRecord(
            "game", "already saved by another import", "Alice", "Bob", 1, "rapid", "win"
        )
        store.save_game_analysis(
            concurrent_import, username, "other-engine", 14, 200, []
        )
        return []

    monkeypatch.setattr("blunder_preventer.importer.analyze_games", fake_analyze)
    with Store(tmp_path / "study.sqlite3", "account-a") as store:
        result = import_recent_games(store, "Alice", str(engine))
        saved = store._execute(
            "SELECT pgn FROM account_games WHERE account_id = ? AND url = ?",
            ("account-a", "game"),
        ).fetchone()

    assert result.puzzles_created == 0
    assert saved["pgn"] == "already saved by another import"
