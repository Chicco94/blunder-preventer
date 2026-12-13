from __future__ import annotations

import chess

from blunder_preventer.motifs import analyze_position_motifs


def _motifs(fen: str) -> dict[str, list[dict[str, str]] | list[str]]:
    return analyze_position_motifs(chess.Board(fen))


def test_detects_pinned_piece() -> None:
    motifs = _motifs("4k3/4r3/8/8/8/8/8/K3R3 w - - 0 1")

    assert any(
        mark["kind"] == "pin" and mark["square"] == "e7"
        for mark in motifs["marks"]
    )


def test_detects_hanging_piece_and_attacker_advantage_arrows() -> None:
    motifs = _motifs("4r1k1/8/8/8/4R3/8/8/K7 b - - 0 1")

    assert any(
        mark["kind"] == "hanging" and mark["square"] == "e4"
        for mark in motifs["marks"]
    )
    assert any(
        arrow["from"] == "e8" and arrow["to"] == "e4" and arrow["kind"] == "attacker"
        for arrow in motifs["arrows"]
    )


def test_detects_mate_in_one_and_fork_threats() -> None:
    mate = _motifs("7k/6pp/5K2/8/8/8/8/6Q1 w - - 0 1")
    fork = _motifs("6k1/3q4/8/8/4N3/8/8/K7 w - - 0 1")

    assert any(mark["kind"] == "mate-threat" for mark in mate["marks"])
    assert any(
        mark["kind"] == "fork" and mark["square"] == "f6"
        for mark in fork["marks"]
    )


def test_detects_overloaded_defender_and_highlights_its_targets() -> None:
    motifs = _motifs("k2r4/6Br/8/8/3Q1b2/8/3R4/K7 w - - 0 1")

    assert any(
        mark["kind"] == "overloaded" and mark["square"] == "d4"
        for mark in motifs["marks"]
    )
    assert {
        (arrow["from"], arrow["to"], arrow["kind"])
        for arrow in motifs["arrows"]
    } >= {
        ("d4", "d2", "overload"),
        ("d4", "g7", "overload"),
    }


def test_starting_position_has_no_motifs() -> None:
    motifs = _motifs(chess.STARTING_FEN)

    assert motifs == {"marks": [], "arrows": [], "summary": []}
