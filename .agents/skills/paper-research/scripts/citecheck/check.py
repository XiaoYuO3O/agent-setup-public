"""把一份筆記從頭檢查到尾。"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Tuple

from .body import _check_citations, _check_kb_note, _check_placeholders
from .note import _check_frontmatter, parse_frontmatter, strip_code_fences
from .references import _check_references, _collect_references
from .urls import _check_urls


def verify_file(
    path: Path,
    check_urls: bool = False,
    timeout: float = 10.0,
    strict_kb: bool = False,
) -> Tuple[List[str], Dict[str, int]]:
    """Verify a single paper-research Markdown note. Returns (defects, stats)."""
    stats = {"refs": 0, "cites": 0, "urls_checked": 0, "cards_checked": 0}
    if not path.is_file():
        return [f"找不到檔案：{path}"], stats
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return [f"{path.name}: 無法以 UTF-8 讀取（{exc}）"], stats

    name = path.name
    fm, start, fm_err = parse_frontmatter(text)
    defects, expected = _check_frontmatter(name, fm, fm_err)
    # 行號要對得上原檔，所以加回前面跳過的行數
    body = [(n + start, line) for n, line in strip_code_fences(text.splitlines()[start:])]
    found, refs = _collect_references(name, body)
    defects += found + _check_references(name, refs, expected)
    stats["refs"] = len(refs.has_source)
    found, stats["cites"] = _check_citations(name, body, set(refs.has_source))
    defects += found + _check_placeholders(name, body)
    if strict_kb or "literature-review" in (fm or {}).get("tags", "").lower():
        found, stats["cards_checked"] = _check_kb_note(name, body)
        defects += found
    if check_urls and refs.urls:
        found, stats["urls_checked"] = _check_urls(name, refs, timeout)
        defects += found
    return defects, stats
