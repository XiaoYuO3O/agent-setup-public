"""拆開一份筆記：開頭的設定欄位和內文。"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from .patterns import REQUIRED_FM_KEYS


def parse_frontmatter(text: str) -> Tuple[Optional[Dict[str, str]], int, Optional[str]]:
    """Parse minimal YAML frontmatter. Returns (data, body_start_line_idx, error)."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None, 0, "檔案開頭缺少 YAML frontmatter 起始標記 '---'"

    end_idx: Optional[int] = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end_idx = i
            break
    if end_idx is None:
        return None, 0, "YAML frontmatter 缺少結尾標記 '---'"

    data: Dict[str, str] = {}
    for raw in lines[1:end_idx]:
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if ":" not in raw:
            continue
        k, v = raw.split(":", 1)
        # Strip inline comment unless inside quotes/URL
        v_clean = v.strip()
        if " #" in v_clean and not v_clean.startswith(("http://", "https://")):
            v_clean = v_clean.split(" #", 1)[0].strip()
        if (v_clean.startswith('"') and v_clean.endswith('"')) or (
            v_clean.startswith("'") and v_clean.endswith("'")
        ):
            v_clean = v_clean[1:-1].strip()
        data[k.strip()] = v_clean

    return data, end_idx + 1, None


def strip_code_fences(lines: List[str]) -> List[Tuple[int, str]]:
    """Return (1-based line_no, line) excluding fenced code blocks."""
    result: List[Tuple[int, str]] = []
    in_fence = False
    for idx, line in enumerate(lines, start=1):
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if not in_fence:
            result.append((idx, line))
    return result


Line = Tuple[int, str]  # (原檔行號, 內容)


def _check_frontmatter(
    name: str, fm: Optional[Dict[str, str]], fm_err: Optional[str]
) -> Tuple[List[str], Optional[int]]:
    """必填欄位；回傳（缺陷, 宣告的來源數）。"""
    if fm_err or fm is None:
        return [f"{name}: {fm_err}"], None
    defects = [
        f"{name}: YAML frontmatter 缺少必填欄位 '{key}'"
        for key in REQUIRED_FM_KEYS
        if not fm.get(key)
    ]
    declared = fm.get("source_count")
    if not declared:
        return defects, None
    try:
        count = int(declared)
    except ValueError:
        return [*defects, f"{name}: source_count 不是合法整數（目前為 '{declared}'）"], None
    if count <= 0:
        return [*defects, f"{name}: source_count 必須為正整數（目前為 {count}）"], None
    return defects, count
