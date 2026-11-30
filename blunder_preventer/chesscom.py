"""Read public game archives from the Chess.com Published Data API."""

from __future__ import annotations

import json
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlparse
from urllib.request import Request, urlopen

from .models import GameRecord

API_ROOT = "https://api.chess.com/pub"
USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_-]{2,25}$")


class ChessComError(RuntimeError):
    """Raised when a public Chess.com profile or archive cannot be retrieved."""


def validate_username(username: str) -> str:
    """Validate and normalize a Chess.com username before constructing a URL."""
    normalized = username.strip()
    if not USERNAME_PATTERN.fullmatch(normalized):
        raise ValueError("Inserisci uno username Chess.com valido (2-25 caratteri).")
    return normalized


def _get_json(url: str, timeout: float = 20) -> dict[str, object]:
    request = Request(
        url,
        headers={"User-Agent": "blunder-preventer/0.1 (local chess study application)"},
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        if exc.code == 404:
            raise ChessComError("Profilo o archivio non trovato su Chess.com.") from exc
        if exc.code == 429:
            raise ChessComError("Chess.com ha limitato le richieste. Riprova più tardi.") from exc
        raise ChessComError(f"Chess.com ha restituito l'errore HTTP {exc.code}.") from exc
    except (TimeoutError, URLError, OSError) as exc:
        raise ChessComError(f"Impossibile raggiungere Chess.com: {exc}") from exc
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ChessComError("Chess.com ha restituito una risposta non valida.") from exc
    if not isinstance(data, dict):
        raise ChessComError("Chess.com ha restituito una risposta non valida.")
    return data


def _archive_url(value: object, username: str) -> str:
    if not isinstance(value, str):
        raise ChessComError("Chess.com ha restituito un archivio non valido.")
    parsed = urlparse(value)
    if parsed.scheme != "https" or parsed.netloc != "api.chess.com":
        raise ChessComError("Chess.com ha restituito un URL di archivio non valido.")
    expected_prefix = f"/pub/player/{username.casefold()}/games/"
    if not parsed.path.casefold().startswith(expected_prefix):
        raise ChessComError("L'archivio non corrisponde al profilo richiesto.")
    return value


def fetch_recent_games(username: str, count: int, request_pause: float = 0.15) -> list[GameRecord]:
    """Return up to ``count`` most recent public games, newest first."""
    username = validate_username(username)
    if count < 1:
        raise ValueError("Il numero di partite deve essere almeno 1.")

    encoded_username = quote(username, safe="")
    profile = _get_json(f"{API_ROOT}/player/{encoded_username}")
    canonical_username = profile.get("username")
    if not isinstance(canonical_username, str):
        raise ChessComError("Il profilo Chess.com non contiene uno username valido.")
    archives_data = _get_json(
        f"{API_ROOT}/player/{quote(canonical_username, safe='')}/games/archives"
    )
    archives = archives_data.get("archives")
    if not isinstance(archives, list):
        raise ChessComError("Non è stato possibile leggere gli archivi delle partite.")

    games: list[GameRecord] = []
    for index, archive in enumerate(reversed(archives)):
        if index and request_pause:
            time.sleep(request_pause)
        archive_data = _get_json(_archive_url(archive, canonical_username))
        month_games = archive_data.get("games")
        if not isinstance(month_games, list):
            continue
        for item in month_games:
            if not isinstance(item, dict):
                continue
            pgn = item.get("pgn")
            white = item.get("white")
            black = item.get("black")
            if (
                not isinstance(pgn, str)
                or not isinstance(white, dict)
                or not isinstance(black, dict)
                or not isinstance(white.get("username"), str)
                or not isinstance(black.get("username"), str)
            ):
                continue
            games.append(
                GameRecord(
                    url=str(item.get("url", "")),
                    pgn=pgn,
                    white=white["username"],
                    black=black["username"],
                    end_time=int(item.get("end_time", 0)),
                    time_class=str(item.get("time_class", "unknown")),
                    result=str(item.get("white", {}).get("result", "unknown")),
                )
            )
        games.sort(key=lambda game: game.end_time, reverse=True)
        if len(games) >= count:
            break
    games.sort(key=lambda game: game.end_time, reverse=True)
    return games[:count]
