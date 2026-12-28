"""找出文末的編號文獻，確認每筆都有真的來源。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from .note import Line
from .patterns import FAKE_HOST_RE, REF_DEF_RE, SOURCE_RE


@dataclass
class References:
    """文末參考文獻：每個編號有沒有真的來源、在哪一行、有哪些網址。"""

    has_source: Dict[int, bool] = field(default_factory=dict)
    urls: Dict[int, List[str]] = field(default_factory=dict)
    lines: Dict[int, int] = field(default_factory=dict)


def _entry_text(body: List[Line], index: int) -> str:
    """一筆文獻的文字，連同後面兩行（例如 "- **出處**：https://..."）。"""
    number, text = body[index]
    for offset in (1, 2):
        if index + offset < len(body):
            next_number, next_line = body[index + offset]
            if next_number - number <= offset + 1 and not REF_DEF_RE.match(next_line):
                text += " " + next_line
    return text


def _collect_references(name: str, body: List[Line]) -> Tuple[List[str], References]:
    """找出全部編號文獻，順便抓假網址。"""
    defects: List[str] = []
    refs = References()
    for index, (number, line) in enumerate(body):
        match = REF_DEF_RE.match(line)
        if not match:
            continue
        ref_id = int(match.group(1))
        valid = False
        for source in SOURCE_RE.findall(_entry_text(body, index)):
            if FAKE_HOST_RE.search(source):
                defects.append(f"{name}:{number}: 引用 [{ref_id}] 使用了範例／假網址：{source}")
                continue
            valid = True
            if source.lower().startswith(("http://", "https://")):
                refs.urls.setdefault(ref_id, []).append(source)
        # 卡片標題 "### [1]" 和文末 "- [1]" 都有時，其中一處有來源就算有
        refs.has_source[ref_id] = refs.has_source.get(ref_id, False) or valid
        refs.lines.setdefault(ref_id, number)
    return defects, refs


def _check_references(name: str, refs: References, expected: Optional[int]) -> List[str]:
    defects = []
    if not refs.has_source:
        defects.append(f"{name}: 未偵測到任何編號參考文獻條目（格式應為 `- [1] ... https://...`）")
    for ref_id in sorted(refs.has_source):
        if not refs.has_source[ref_id]:
            defects.append(
                f"{name}:{refs.lines[ref_id]}: 參考文獻 [{ref_id}] 缺少真實來源"
                "（需含 http(s)://、doi:、arXiv: 或專利號）"
            )
    if expected is not None and len(refs.has_source) < expected:
        defects.append(
            f"{name}: frontmatter 宣告 source_count={expected}，"
            f"但實際僅核實到 {len(refs.has_source)} 筆編號來源"
        )
    return defects
