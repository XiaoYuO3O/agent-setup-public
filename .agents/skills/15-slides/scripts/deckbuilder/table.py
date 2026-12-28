"""把資料填進表格。"""

from __future__ import annotations

import sys
from typing import Any

from pptx.enum.text import MSO_ANCHOR
from pptx.util import Inches

from .text_box import add_formatted_runs
from .text_fit import CELL_MARGIN_X_IN, CELL_MARGIN_Y_IN, _char_em, estimate_height_in, visible_text
from .theme import hex_to_rgb

MIN_ROW_IN = 0.36
SMALLEST_PT = 10


def _column_widths(grid: list[list[str]], width: float) -> list[float]:
    """Column widths proportional to sqrt(content width), with a floor so no column starves."""
    weights = []
    for column in zip(*grid):
        chars = max(sum(_char_em(ch) for ch in visible_text(text)) for text in column)
        weights.append(max(chars, 4.0) ** 0.5)
    floor = 0.6 / len(weights)
    fracs = [max(w / sum(weights), floor) for w in weights]
    return [width * f / sum(fracs) for f in fracs]


def _row_heights(
    grid: list[list[str]], col_widths: list[float], h_size: int, c_size: int
) -> list[float]:
    heights = []
    for r, row in enumerate(grid):
        size = c_size if r else h_size
        cells = [
            estimate_height_in(text, size, w - 2 * CELL_MARGIN_X_IN) + 2 * CELL_MARGIN_Y_IN
            for text, w in zip(row, col_widths)
        ]
        heights.append(max(MIN_ROW_IN, *cells))
    return heights


def _fit(
    grid: list[list[str]], col_widths: list[float], max_height: float, h_size: int, c_size: int
) -> tuple[list[float], int, int]:
    """Shrink fonts until the table fits, then spread spare room so short tables look airy."""
    heights = _row_heights(grid, col_widths, h_size, c_size)
    while sum(heights) > max_height and c_size > SMALLEST_PT:
        c_size -= 1
        h_size = max(c_size, h_size - 1)
        heights = _row_heights(grid, col_widths, h_size, c_size)
    spare = max_height - sum(heights)
    if spare > 0:
        bonus = min(spare / len(grid), 0.30)
        heights = [h + bonus for h in heights]
    if sum(heights) > max_height:
        print(
            f"[WARN] 表格估計高度 {sum(heights):.2f} in 超出可用 {max_height:.2f} in，"
            "請精簡表格文字",
            file=sys.stderr,
        )
    return heights, h_size, c_size


def _lay_out(table: Any, col_widths: list[float], heights: list[float]) -> None:
    for c, col_width in enumerate(col_widths):
        table.columns[c].width = Inches(col_width)
    for r, height in enumerate(heights):
        table.rows[r].height = Inches(height)
        for c in range(len(col_widths)):
            cell = table.cell(r, c)
            cell.margin_left = cell.margin_right = Inches(CELL_MARGIN_X_IN)
            cell.margin_top = cell.margin_bottom = Inches(CELL_MARGIN_Y_IN)


def _background(row: int, highlighted: bool) -> str:
    if row == 0:
        return "table_header"
    if highlighted:
        return "table_highlight"
    return "card_bg" if row % 2 else "table_alt"


def _populate_table(
    slide: Any,
    left: float,
    top: float,
    width: float,
    max_height: float,
    headers: list[Any],
    rows: list[list[Any]],
    highlight_rows: set[int],
    palette: dict[str, str],
    font_name: str,
    header_size: int = 15,
    cell_size: int = 13,
) -> float:
    """Render a styled native table and return its (estimated) bottom Y coordinate in inches.

    PowerPoint grows rows to fit wrapped text when it opens the file, so a fixed table height
    under-reports the real bottom and later shapes (footnotes) overlap. We size columns by
    content, estimate each row's wrapped height, and shrink fonts until the table fits.
    """
    if not headers:
        return top
    n_cols = len(headers)
    grid = [[str(h) for h in headers]]
    grid += [[str(row[c]) if c < len(row) else "" for c in range(n_cols)] for row in rows]
    col_widths = _column_widths(grid, width)
    # Sparse tables read better with larger type: start up to 17pt and shrink until it fits.
    sizes = max(header_size, 16), max(cell_size, 17)
    heights, h_size, c_size = _fit(grid, col_widths, max_height, *sizes)

    box = [Inches(x) for x in (left, top, width, sum(heights))]
    table = slide.shapes.add_table(len(grid), n_cols, *box).table
    _lay_out(table, col_widths, heights)
    for r, row in enumerate(grid):
        highlighted = r - 1 in highlight_rows
        size, color = (c_size, "text") if r else (h_size, "table_header_text")
        for c, text in enumerate(row):
            cell = table.cell(r, c)
            cell.fill.solid()
            cell.fill.fore_color.rgb = hex_to_rgb(palette[_background(r, highlighted)])
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            paragraph = cell.text_frame.paragraphs[0]
            paragraph.text = ""
            bold = r == 0 or (highlighted and c == 0)
            add_formatted_runs(paragraph, text, font_name, size, palette, color, base_bold=bold)
    return top + sum(heights)
