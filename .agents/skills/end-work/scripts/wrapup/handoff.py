"""把摘要寫進交接單和歷史檔。這裡只算出新內容，由 flow.py 決定什麼時候存檔。"""

from __future__ import annotations

import re
from pathlib import Path

from .errors import StopError
from .summary import OPEN_MARKS, Summary
from .textfile import ITEM, TextFile

EMPTY = re.compile(r"^(- )?（?(目前)?無）?。?$")
UPDATED = re.compile(r"(- \*\*最後更新(?:時間)?\*\*[：:])")
MIN_FRAGMENT = 6


def _take_resolved(doc: TextFile, fragment: str) -> str:
    """把已解決的那一條從交接單拿出來，回傳要放進歷史的文字。"""
    found = []
    for mark in OPEN_MARKS.values():
        section = doc.section(lambda head, m=mark: m in head)
        if section:
            found += [
                (i, j) for i, j in doc.items(*section) if fragment in "\n".join(doc.lines[i:j])
            ]
    if len(fragment) < MIN_FRAGMENT or len(found) != 1:
        raise StopError(
            f"「解決」的「{fragment[:40]}」在交接單找到 {len(found)} 條，"
            f"要剛好 1 條（至少抄 {MIN_FRAGMENT} 個字）"
        )
    start, end = found[0]
    block = [line.rstrip("\r") for line in doc.lines[start:end]]
    del doc.lines[start:end]
    return "\n".join(["- 已解決：" + ITEM.sub("", block[0], count=1), *block[1:]])


def _add_open(doc: TextFile, name: str, mark: str, items: list[str]) -> None:
    section = doc.section(lambda head: mark in head)
    if not section:
        if items:
            raise StopError(f"交接單沒有 {mark} 段落，放不下「{name}」")
        return
    start, end = section
    if not items:
        if not any(line.strip() and line.strip() != "---" for line in doc.lines[start + 1 : end]):
            doc.insert(start + 1, ["- 無。"])
        return
    for i in reversed(range(start + 1, end)):
        if EMPTY.match(doc.lines[i].strip()):
            del doc.lines[i]
    at = start + 1
    while at < len(doc.lines) and not doc.lines[at].strip():
        at += 1
    if at >= len(doc.lines) or doc.lines[at].startswith("## "):
        at = start + 1
    doc.insert(at, items)


def _add_record(
    doc: TextFile, history: TextFile | None, title: str, day: str, record: list[str]
) -> None:
    """完成的事：有歷史檔就放歷史檔，沒有才放交接單的 ✅ 段落。"""
    if history:
        first = next(
            (i for i, line in enumerate(history.lines) if line.startswith("## ")),
            len(history.lines),
        )
        history.insert(first, [f"## {day} {title}", *record, ""])
        return
    section = doc.section(lambda head: "✅" in head)
    if not section:
        raise StopError("交接單沒有 ✅ 段落，也沒有 handoff-歷史.md，放不下「完成」")
    doc.insert(
        section[0] + 1, [f"- **{day}｜{title}**", *["  " + x.replace("\n", "\n  ") for x in record]]
    )


def _stamp(doc: TextFile, title: str, day: str) -> None:
    for i, line in enumerate(doc.lines):
        if match := UPDATED.match(line):
            doc.lines[i] = f"{match[1]}{day}（{title}）{doc.tail}"
            return


def apply(root: Path, summary: Summary, day: str) -> list[TextFile]:
    """把摘要放進交接單和歷史檔，只算出新內容，還不存檔。

    Args:
        root: 專案資料夾。
        summary: 這次的摘要。
        day: 日期，例如 2026-01-31。

    Returns:
        有改到的檔，由呼叫的人決定什麼時候存。

    Raises:
        StopError: 交接單缺少需要的段落，或「解決」對不到剛好一條。
    """
    doc = TextFile(root / "handoff.md")
    history_path = root / "handoff-歷史.md"
    history = TextFile(history_path) if history_path.is_file() else None
    moved = [_take_resolved(doc, item[2:].strip()) for item in summary.resolved]
    for name, mark in OPEN_MARKS.items():
        _add_open(doc, name, mark, summary.open_items[name])
    if summary.done or moved:
        _add_record(doc, history, summary.headline, day, summary.done + moved)
    _stamp(doc, summary.headline, day)
    return [f for f in (doc, history) if f and f.changed()]
