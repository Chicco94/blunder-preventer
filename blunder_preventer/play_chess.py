"""Browser-based chess game against a local Stockfish WASM engine."""

from __future__ import annotations

from functools import lru_cache

import streamlit.components.v2 as components

from .chessboard import PIECE_IMAGES


@lru_cache(maxsize=1)
def _play_component():
    return components.component(
        "blunder-preventer.play_chess",
        html='<div class="bp-play-chess"></div>',
        css="play.css",
        js="play.js",
    )


def render_play_chess():
    """Mount the self-contained, client-side game interface."""
    return _play_component()(
        data={"piece_images": PIECE_IMAGES},
        width="stretch",
        height=860,
    )
