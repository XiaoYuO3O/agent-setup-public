"""每一種版面必填什麼、最多放幾個。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

VALID_LAYOUTS = {
    "title",
    "section",
    "bullets",
    "content",
    "cards",
    "two_column",
    "compare",
    "stat",
    "table",
    "exec_summary",
    "table_analysis",
    "process_caveat",
    "decision_summary",
    "full_image",
    "diagram",
}


def _resolve_asset(rel_or_abs: str, base_dir: Path) -> Path:
    p = Path(rel_or_abs)
    return p if p.is_absolute() else (base_dir / p)


def _has(value: Any) -> bool:
    return isinstance(value, list) and len(value) > 0


def _limited(prefix: str, value: Any, limit: int, missing: str, many: str) -> list[str]:
    """清單不能是空的，也不能超過上限。"""
    if not _has(value):
        return [f"H2: {prefix}{missing}"]
    return [f"H6: {prefix} {many.format(len(value))}"] if len(value) > limit else []


def _check_bullets(prefix: str, layout: str, slide: dict[str, Any], base_dir: Path) -> list[str]:
    items = slide.get("bullets") if "bullets" in slide else slide.get("items")
    missing = f"（{layout}）缺少非空 bullets/items 清單。"
    return _limited(prefix, items, 7, missing, "bullets 數量過多（{} 條 > 上限 7 條）。")


def _check_cards(prefix: str, layout: str, slide: dict[str, Any], base_dir: Path) -> list[str]:
    cards = slide.get("cards")
    many = "卡片數過多（{} 張 > 上限 6 張）。"
    out = _limited(prefix, cards, 6, "（cards）缺少非空 cards 清單。", many)
    for number, card in enumerate(cards if _has(cards) else [], start=1):
        if not isinstance(card, dict) or not any(map(card.get, ("heading", "title", "body"))):
            out.append(f"H2: {prefix} 第 {number} 張卡片缺少 heading/body。")
            continue
        icon = card.get("icon")
        if isinstance(icon, str) and icon.strip() and not _resolve_asset(icon, base_dir).is_file():
            out.append(f"H3: {prefix} 第 {number} 張卡片圖標檔不存在：{icon}")
    return out


def _check_two_sides(prefix: str, layout: str, slide: dict[str, Any], base_dir: Path) -> list[str]:
    out = []
    for side, name in (("left", "左欄"), ("right", "右欄")):
        nested = slide.get(side)
        items = slide.get(f"{side}_items") or (
            nested.get("items") if isinstance(nested, dict) else None
        )
        if not _has(items):
            where = f"{side}_items / {side}.items"
            out.append(f"H2: {prefix}（{layout}）缺少非空{name}內容（{where}）。")
    return out


def _check_stat(prefix: str, layout: str, slide: dict[str, Any], base_dir: Path) -> list[str]:
    many = "stat 指標數過多（{} 個 > 上限 4 個）。"
    return _limited(prefix, slide.get("stats"), 4, "（stat）缺少非空 stats 清單。", many)


def _check_rows(prefix: str, slide: dict[str, Any], headers: Any, rows: list[Any]) -> list[str]:
    out = []
    if _has(headers):
        for number, row in enumerate(rows, start=1):
            if not isinstance(row, list) or len(row) != len(headers):
                got = len(row) if isinstance(row, list) else "N/A"
                out.append(
                    f"H2: {prefix} 表格第 {number} 列欄數（{got}）與表頭（{len(headers)}）不一致。"
                )
    marked = slide.get("highlight_rows")
    inside = isinstance(marked, list) and all(
        isinstance(row, int) and 0 <= row < len(rows) for row in marked
    )
    if marked is not None and not inside:
        span = f"0..{len(rows) - 1}"
        out.append(f"H5: {prefix} highlight_rows={marked} 索引越界（合法範圍 {span}）。")
    return out


def _check_table(prefix: str, layout: str, slide: dict[str, Any], base_dir: Path) -> list[str]:
    headers, rows = slide.get("headers"), slide.get("rows")
    many = "表格欄數過多（{} 欄 > 上限 6 欄）。"
    out = _limited(prefix, headers, 6, f"（{layout}）缺少非空 headers。", many)
    many = "表格列數過多（{} 列 > 上限 8 列）。"
    out += _limited(prefix, rows, 8, f"（{layout}）缺少非空 rows。", many)
    if _has(rows):
        out += _check_rows(prefix, slide, headers, rows)
    if layout == "table_analysis" and not _has(slide.get("insights")):
        out.append(f"H2: {prefix}（table_analysis）缺少右側非空 insights 解讀卡。")
    return out


def _check_exec(prefix: str, layout: str, slide: dict[str, Any], base_dir: Path) -> list[str]:
    many = "exec_summary KPI 過多（{} 顆 > 上限 4 顆）。"
    out = _limited(prefix, slide.get("kpis"), 4, "（exec_summary）缺少非空 kpis。", many)
    if not _has(slide.get("summary_items")):
        out.append(f"H2: {prefix}（exec_summary）缺少非空 summary_items。")
    return out


def _check_process(prefix: str, layout: str, slide: dict[str, Any], base_dir: Path) -> list[str]:
    many = "process_caveat 步驟過多（{} 步 > 上限 5 步）。"
    return _limited(prefix, slide.get("steps"), 5, "（process_caveat）缺少非空 steps。", many)


def _check_decision(prefix: str, layout: str, slide: dict[str, Any], base_dir: Path) -> list[str]:
    keys = ("conclusion_items", "limit_items", "decision_items")
    if any(_has(slide.get(key)) for key in keys):
        return []
    return [f"H2: {prefix}（decision_summary）至少須有一組非空 {' / '.join(keys)}。"]


def _check_picture(prefix: str, layout: str, slide: dict[str, Any], base_dir: Path) -> list[str]:
    image = slide.get("image")
    if isinstance(image, str) and image.strip():
        return []
    return [f"H2: {prefix}（{layout}）缺少 image 路徑。"]


LAYOUT_CHECKS: dict[str, Callable[[str, str, dict[str, Any], Path], list[str]]] = {
    "bullets": _check_bullets,
    "content": _check_bullets,
    "cards": _check_cards,
    "two_column": _check_two_sides,
    "compare": _check_two_sides,
    "stat": _check_stat,
    "table": _check_table,
    "table_analysis": _check_table,
    "exec_summary": _check_exec,
    "process_caveat": _check_process,
    "decision_summary": _check_decision,
    "full_image": _check_picture,
    "diagram": _check_picture,
}
