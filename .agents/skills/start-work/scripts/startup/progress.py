"""從交接單和駕駛艙摘出重點。看不到的部分一定留下行號，不默默省略。"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from wrapup import cockpit
from wrapup.textfile import TextFile

from . import markdown, outline
from .markdown import Section

RECENT = 3
UPDATED = re.compile(r"(?:(?:最後)?更新(?:時間|日期)?|Last updated)[^：:\n]*[：:]\**\s*(.+)", re.I)
UNTICKED = re.compile(r"(?:[-*]\s+)?\[ \]")
Place = tuple  # (標題, 開始, 結束)


@dataclass
class Handoff:
    """交接單的重點。intro 是最前面、第一個小標題之前的內容。"""

    updated: str = ""
    size: int = 0
    intro: list[str] = field(default_factory=list)
    intro_place: Place | None = None
    opened: dict[str, list[Section]] = field(default_factory=dict)
    done: list[Section] = field(default_factory=list)
    recent: list[str] = field(default_factory=list)
    is_dated: bool = True
    rules: list[Section] = field(default_factory=list)
    others: list[Place] = field(default_factory=list)


@dataclass
class Cockpit:
    """駕駛艙的重點。place 是進度段的位置，沒認出來是 None。"""

    path: Path
    place: Place | None = None
    recent: list[str] = field(default_factory=list)
    is_dated: bool = True
    count: int = 0
    unchecked: int = 0
    rules: list[Section] = field(default_factory=list)
    others: list[Place] = field(default_factory=list)


def _latest(texts: list[str], newest_first: bool) -> tuple[list[str], bool]:
    # 有日期的照日期挑；同一天的，照原本的排法決定誰比較新。都沒有日期就照順序拿
    done = [text for text in texts if not UNTICKED.match(text)]
    ordered = done if newest_first else done[::-1]
    dated = [(match[0], text) for text in ordered if (match := cockpit.DATE.search(text))]
    if not dated:
        return (done[:RECENT] if newest_first else done[-RECENT:]), False
    latest = sorted(dated, key=lambda pair: pair[0], reverse=True)
    return [text for _, text in latest][:RECENT], True


def _newest_first(texts: list[str]) -> bool:
    days = [match[0] for text in texts if (match := cockpit.DATE.search(text))]
    return not days or days[0] >= days[-1]


def _read_intro(path: Path, sections: list[Section], result: Handoff) -> None:
    # 最前面的內容：第一個標題之前的，加上大標題自己的
    entries, last = markdown.preamble(path)
    start = 1 if entries else 0
    if sections and sections[0].level == 1 and sections[0].own_end > sections[0].start + 1:
        first = sections[0]
        own = (first.title, first.start, first.own_end)
        result.others = [place for place in result.others if place != own]
        entries, start, last = entries + first.own_entries, start or first.start, first.own_end
    result.intro = [entry for entry in entries if not UPDATED.search(entry)]
    result.intro_place = ("開頭", start, last) if start else None


def read_handoff(path: Path) -> Handoff:
    """讀交接單。

    Args:
        path: handoff.md 的位置。

    Returns:
        各種未結事項、完成紀錄、要遵守的規定和其他段落。
    """
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    sections = markdown.read(path)
    kinds = outline.sort(sections)
    updated = UPDATED.search(text)
    result = Handoff(updated[1].strip() if updated else "", len(text))
    result.opened = {name: kinds[name] for name in outline.OPEN}
    result.done, result.rules = kinds[outline.DONE], kinds[outline.RULES]
    finished = [entry for section in result.done for entry in section.entries]
    result.recent, result.is_dated = _latest(finished, _newest_first(finished))
    used = [section for found in kinds.values() for section in found]
    result.others = outline.rest(sections, used)
    _read_intro(path, sections, result)
    return result


def read_cockpit(path: Path) -> Cockpit:
    """讀駕駛艙。

    Args:
        path: 駕駛艙的位置。

    Returns:
        最近幾條進度、總條數、踩過的坑和其他段落。
    """
    doc, result = TextFile(path), Cockpit(path)
    sections = markdown.read(path)
    found = cockpit.progress(doc)
    used: list[Section] = []
    if found:
        head, items, newest_first = found
        texts = ["\n".join(x.rstrip("\r") for x in doc.lines[a:b]) for a, b in items]
        result.count = len(texts)
        result.unchecked = sum(bool(UNTICKED.match(text)) for text in texts)
        result.recent, result.is_dated = _latest(texts, newest_first)
        used = [section for section in sections if section.start == head + 1]
        result.place = next(((x.title, x.start, x.end) for x in used), None)
    result.rules = [x for x in outline.sort(sections)[outline.RULES] if x not in used]
    result.others = outline.rest(sections, [*used, *result.rules])
    return result
