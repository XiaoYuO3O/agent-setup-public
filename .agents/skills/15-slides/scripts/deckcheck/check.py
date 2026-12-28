"""把一份 deck.json 從頭檢查到尾。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .layouts import LAYOUT_CHECKS, VALID_LAYOUTS, _has, _resolve_asset
from .talk import _check_talk_mode
from .text import (
    EDU_PII_RE,
    PLACEHOLDER_RE,
    SECRET_PATTERNS,
    _check_balanced_tags,
    _iter_strings,
    _strip_markup,
)

VALID_THEMES = {"sensebar-dark", "clean-light", "ocean-tech", "exec-report"}


def _check_title(prefix: str, layout: str, slide: dict[str, Any], max_title_len: int) -> list[str]:
    """Title presence & length check (H2, H6)."""
    title = slide.get("title")
    if layout == "full_image":
        return []
    if not isinstance(title, str) or not title.strip():
        return [f"H2: {prefix}（{layout}）缺少非空 title。"]
    clean = _strip_markup(title)
    if layout == "title" or len(clean) <= max_title_len:
        return []
    size = f"{len(clean)} 字 > 上限 {max_title_len} 字"
    return [f"H6: {prefix} 標題過長（{size}）：「{clean}」"]


def _check_slide(
    prefix: str, slide: Any, base_dir: Path, max_title_len: int, talk_mode: bool
) -> list[str]:
    if not isinstance(slide, dict):
        return [f"H2: {prefix} 不是合法 JSON 物件。"]
    layout = str(slide.get("layout", "bullets")).lower()
    if layout not in VALID_LAYOUTS:
        return [f"H2: {prefix} layout='{layout}' 不受 build_pptx.py 支援。"]
    out = _check_title(prefix, layout, slide, max_title_len)
    if layout in LAYOUT_CHECKS:
        out += LAYOUT_CHECKS[layout](prefix, layout, slide, base_dir)
    if talk_mode:
        out += _check_talk_mode(prefix, layout, slide)
    # H3: Check slide-level image references
    for key in ("bg_image", "background_image", "image"):
        value = slide.get(key)
        if isinstance(value, str) and value.strip():
            if not _resolve_asset(value, base_dir).is_file():
                out.append(f"H3: {prefix} 參考圖片不存在（{key}）：{value}")
    return out


def _check_strings(spec: dict[str, Any], edu_mode: bool) -> list[str]:
    """H4, H7: String-wide tag balance, secret scan, placeholder & edu PII scan."""
    out = []
    for where, text in _iter_strings(spec):
        out += [f"H4: 欄位 {where} {issue}" for issue in _check_balanced_tags(text)]
        for label, pattern in SECRET_PATTERNS:
            if pattern.search(text):
                out.append(f"H7: 欄位 {where} 疑含敏感機密（{label}），嚴禁寫入簡報。")
        if PLACEHOLDER_RE.search(text):
            out.append(f"H2/S4: 欄位 {where} 殘留未替換佔位文字（TODO/TBD/Lorem ipsum）。")
        if edu_mode and EDU_PII_RE.search(text):
            out.append(
                f"H7: 欄位 {where} 違反教育去識別化紅線（含學生真實姓名欄位），應改為班級＋座號。"
            )
    return out


def check_deck_spec(
    spec_path: Path,
    max_title_len: int = 45,
    edu_mode: bool = False,
    talk_mode: bool = False,
) -> list[str]:
    """Return a list of human-readable defects. Empty list means PASS."""
    if not spec_path.is_file():
        return [f"H1: 找不到簡報規格檔：{spec_path}"]
    try:
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return [f"H1: 無法解析 UTF-8 JSON：{exc}"]
    if not isinstance(spec, dict):
        return ["H1: deck.json 頂層必須是 JSON 物件（object）。"]

    defects: list[str] = []
    theme = spec.get("theme", "sensebar-dark")
    if not isinstance(theme, str) or theme not in VALID_THEMES:
        defects.append(f"H1: theme='{theme}' 不在允許清單 {sorted(VALID_THEMES)} 內。")
    slides = spec.get("slides")
    if not _has(slides):
        return [*defects, "H1: 'slides' 必須為非空陣列。"]
    if theme == "exec-report" and spec.get("page_numbers") is not True:
        note = "theme 為 'exec-report' 時，頂層必須設定 \"page_numbers\": true。"
        defects.append(f"H5: {note}")
    base_dir = spec_path.parent.resolve()
    for number, slide in enumerate(slides, start=1):
        defects += _check_slide(f"第 {number} 頁", slide, base_dir, max_title_len, talk_mode)
    return [*defects, *_check_strings(spec, edu_mode)]
