from __future__ import annotations

import pytest

from blunder_preventer import chesscom
from blunder_preventer.chesscom import ChessComError, fetch_recent_games, validate_username


def _game(url: str, end_time: int, white: str = "Alice", black: str = "Bob") -> dict:
    return {
        "url": url,
        "pgn": f'[White "{white}"]\n[Black "{black}"]\n\n1. e4 *',
        "end_time": end_time,
        "time_class": "rapid",
        "white": {"username": white, "result": "win"},
        "black": {"username": black, "result": "resigned"},
    }


def test_fetch_recent_games_reads_latest_archives_and_sorts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    old_archive = "https://api.chess.com/pub/player/alice/games/2026/01"
    latest_archive = "https://api.chess.com/pub/player/alice/games/2026/02"
    responses = {
        "https://api.chess.com/pub/player/Alice": {"username": "alice"},
        "https://api.chess.com/pub/player/alice/games/archives": {
            "archives": [old_archive, latest_archive]
        },
        latest_archive: {
            "games": [_game("game-3", 3), _game("game-2", 2), _game("game-1", 1)]
        },
    }
    requested: list[str] = []

    def fake_get_json(url: str) -> dict:
        requested.append(url)
        return responses[url]

    monkeypatch.setattr(chesscom, "_get_json", fake_get_json)

    games = fetch_recent_games("Alice", 2, request_pause=0)

    assert [game.url for game in games] == ["game-3", "game-2"]
    assert [(game.white, game.black, game.result) for game in games] == [
        ("Alice", "Bob", "win"),
        ("Alice", "Bob", "win"),
    ]
    assert old_archive not in requested


def test_username_validation_rejects_url_like_values() -> None:
    assert validate_username(" Alice_1 ") == "Alice_1"
    with pytest.raises(ValueError):
        validate_username("https://example.com")


def test_fetch_recent_games_rejects_empty_archive_index(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        chesscom,
        "_get_json",
        lambda url: {"username": "alice"} if url.endswith("/alice") else {"invalid": []},
    )
    with pytest.raises(ChessComError, match="archivi"):
        fetch_recent_games("alice", 1, request_pause=0)
