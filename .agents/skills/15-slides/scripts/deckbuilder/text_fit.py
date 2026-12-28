"""估文字會占多高，挑放得下的字級。"""

from __future__ import annotations

import math
import re
import sys
import unicodedata
from typing import Any

MARKER_STRIP_PATTERN = re.compile(r"\*\*|==|\[/?(?:PASS|FAIL|WARN)\]")


# --- Text-fit estimation (PowerPoint never re-flows python-pptx output, so we estimate) ---
# Natural single-spaced line height measured in PowerPoint renders (Noto Sans TC): ~1.2 em.
LINE_HEIGHT_EM = 1.22


# Wrapping breaks at word/punctuation boundaries, so real lines are slightly wider than glyph sums.
WRAP_SLACK = 1.04


TEXTBOX_MARGIN_X_IN = 0.10  # make_textbox left+right margins


TEXTBOX_MARGIN_Y_IN = 0.06


CELL_MARGIN_X_IN = 0.08


CELL_MARGIN_Y_IN = 0.04


def visible_text(text: Any) -> str:
    return MARKER_STRIP_PATTERN.sub("", str(text))


def _char_em(ch: str) -> float:
    if unicodedata.east_asian_width(ch) in ("W", "F"):
        return 1.0
    if ch.isupper() or ch.isdigit():
        return 0.58
    if ch == " ":
        return 0.28
    return 0.48


def estimate_lines(text: Any, font_size: float, width_in: float) -> int:
    width_pt = max(width_in, 0.1) * 72.0
    total = 0
    for segment in visible_text(text).split("\n"):
        seg_pt = sum(_char_em(ch) for ch in segment) * font_size * WRAP_SLACK
        total += max(1, math.ceil(seg_pt / width_pt))
    return total


def estimate_height_in(
    text: Any, font_size: float, width_in: float, line_spacing: float = 1.0
) -> float:
    return (
        estimate_lines(text, font_size, width_in) * font_size * LINE_HEIGHT_EM * line_spacing / 72.0
    )


def estimate_paragraphs_height_in(
    items: list[Any], font_size: float, width_in: float, line_spacing: float, space_after_pt: float
) -> float:
    h = sum(estimate_height_in(it, font_size, width_in, line_spacing) for it in items)
    return h + space_after_pt * max(len(items) - 1, 0) / 72.0


def fit_font_size(
    items: list[Any],
    base_size: int,
    min_size: int,
    width_in: float,
    height_in: float,
    line_spacing: float,
    space_after_pt: float = 0.0,
) -> int:
    """Largest font size (<= base_size, >= min_size) whose estimated height fits the box."""
    inner_w = width_in - TEXTBOX_MARGIN_X_IN
    inner_h = height_in - TEXTBOX_MARGIN_Y_IN
    size = base_size
    while size > min_size:
        spacing_scaled = space_after_pt * size / base_size
        if (
            estimate_paragraphs_height_in(items, size, inner_w, line_spacing, spacing_scaled)
            <= inner_h
        ):
            break
        size -= 1
    if size == min_size:
        need = estimate_paragraphs_height_in(
            items, size, inner_w, line_spacing, space_after_pt * size / base_size
        )
        if need > inner_h:
            print(
                f"[WARN] 文字估計高度 {need:.2f} in 超出框高 {inner_h:.2f} in（已縮至 {min_size}pt），請精簡內容",
                file=sys.stderr,
            )
    return size


def strip_note_prefix(text: Any) -> str:
    return re.sub(r"^\s*(?:註|注|Note)\s*[:：]\s*", "", str(text))
