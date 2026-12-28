"""看內文：引用編號、佔位字、卡片證據。"""

from __future__ import annotations

import itertools
import re
from typing import List, Set, Tuple

from .note import Line
from .patterns import (
    CARD_HEADING_RE,
    EVIDENCE_RE,
    INLINE_CITE_RE,
    PLACEHOLDER_PATTERNS,
    SURVEY_HEADING_RE,
)


def _check_citations(name: str, body: List[Line], valid: Set[int]) -> Tuple[List[str], int]:
    """內文引用的編號都要在清單裡；回傳（缺陷, 引用了幾個編號）。"""
    defects = []
    cited: Set[int] = set()
    for number, line in body:
        for match in INLINE_CITE_RE.finditer(line):
            ref_id = int(match.group(1))
            cited.add(ref_id)
            if valid and ref_id not in valid:
                defects.append(
                    f"{name}:{number}: 內文出現孤兒引用編號 [{ref_id}]"
                    f"（不在參考清單 {sorted(valid)} 內）"
                )
    return defects, len(cited)


def _check_placeholders(name: str, body: List[Line]) -> List[str]:
    return [
        f"{name}:{number}: 偵測到未完成佔位符 '{label}'"
        for number, line in body
        for label, pattern in PLACEHOLDER_PATTERNS
        if pattern.search(line)
    ]


def _check_kb_note(name: str, body: List[Line]) -> Tuple[List[str], int]:
    """結構化調研筆記：要有限制與反例，每張卡片要有頁碼證據；回傳（缺陷, 卡片數）。"""
    defects = []
    if not any(SURVEY_HEADING_RE.match(line) for _, line in body):
        defects.append(
            f"{name}: 結構化調研筆記缺少 Survey／綜述／限制與反例章節"
            "（需含如 `## 5. Survey 綜述與限制／反例提醒`）"
        )
    cards = 0
    for index, (number, line) in enumerate(body):
        match = CARD_HEADING_RE.match(line)
        if not match:
            continue
        cards += 1
        block = itertools.takewhile(
            lambda item: not re.match(r"^\s*#{1,3}\s+", item[1]), body[index + 1 :]
        )
        if not EVIDENCE_RE.search("\n".join(text for _, text in block)):
            defects.append(
                f"{name}:{number}: 代表性論文精要卡片 [{match.group(1)}] 缺少頁碼／章節／圖表證據線索"
                "（如 p.5、Section 3、Table 1，或標註「原文未載」）"
            )
    return defects, cards
