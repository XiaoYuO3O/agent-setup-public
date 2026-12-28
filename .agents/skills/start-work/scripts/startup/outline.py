"""認出每個段落是哪一種：待修、受阻、未驗證、下一步、已完成、要遵守的規定。"""

from __future__ import annotations

import re

from .markdown import Section

DONE = "✅ 已完成"
RULES = "📎 要遵守"
OPEN = {  # 顯示名稱（第一個字是標題會用的符號） → 標題會用的字
    "❌ 失敗／待修": r"失敗|待修|未完成|Failed",
    "⏸ 受阻／等外部條件": r"受阻|等外部|Blocked",
    "🧪 未驗證": r"未驗證|Unverified",
    "📬 指派中任務": r"指派中",
    "🎯 下一步": r"下一步|下次開工|接續|Next",
}
KINDS = {**OPEN, DONE: "已完成|(?<!未)完成事項"}
KEEP = re.compile(r"仍要|還要守|遵守|踩過的坑|踩坑|的坑|規定")
AVOID = re.compile(r"不要做|不要再|^[^（(]*嘗試")  # 試過不行的事，不是等著修的事


def kind_of(title: str) -> tuple[str, bool]:
    """看標題認出是哪一種段落。

    Args:
        title: 段落標題。

    Returns:
        (種類, 符號和字是不是都對)；認不出來種類是空的。
    """
    symbols = [(title.index(name[0]), name) for name in KINDS if name[0] in title]
    symbol = min(symbols)[1] if symbols else ""  # 「✅ 已完成（原 ❌ 失敗項）」看最前面的
    sure = bool(symbol) and bool(re.search(KINDS[symbol], title, re.I))
    if AVOID.search(title):
        return RULES, False
    if KEEP.search(title) and not (sure and symbol in OPEN):
        return RULES, False  # 「已完成紀錄裡仍要遵守的事」是規定，不是做完的事
    if sure:
        return symbol, True
    # 「下一步（失敗時改走 B）」以先出現的字為準
    spots = [(m.start(), name) for name, w in KINDS.items() if (m := re.search(w, title, re.I))]
    return (min(spots)[1] if spots else symbol), False


def sort(sections: list[Section]) -> dict[str, list[Section]]:
    """把段落分類。

    Args:
        sections: 一份文件的全部段落。

    Returns:
        {種類: 段落}。已經分類的段落，底下的小標題跟著它，除非小標題的符號和字都對。
    """
    found: dict[str, list[Section]] = {name: [] for name in (*KINDS, RULES)}
    placed: list[tuple[str, Section]] = []
    for section in sections:
        if section.level == 1 and all(section.covers(x) for x in sections if x is not section):
            continue  # 文件自己的標題
        name, sure = kind_of(section.title)
        parents = [(kind, other) for kind, other in placed if other.covers(section)]
        if name and (not parents or (sure and name not in [kind for kind, _ in parents])):
            for _, other in parents:
                other.taken.append(section)
            found[name].append(section)
            placed.append((name, section))
    return found


def rest(sections: list[Section], used: list[Section]) -> list[tuple[str, int, int]]:
    """列出還沒提到的段落，免得有內容卻沒人知道。

    Args:
        sections: 一份文件的全部段落。
        used: 已經列在別處的段落。

    Returns:
        (標題, 開始, 結束)；包著已列段落的大標題只算它自己的內容。
    """
    found: list[tuple[str, int, int]] = []
    covered: list[Section] = list(used)
    for section in sections:
        if section in used or any(x.covers(section) for x in covered):
            continue
        if any(section.covers(x) for x in used) or section.level == 1:
            if section.own_end > section.start + 1:
                found.append((section.title, section.start, section.own_end))
            continue
        found.append((section.title, section.start, section.end))
        covered.append(section)
    return found
