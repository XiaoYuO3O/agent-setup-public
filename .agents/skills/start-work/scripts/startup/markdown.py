"""把 Markdown 切成段落和條目。行號從 1 開始，方便回去查原文。"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

HEADING = re.compile(r"(#{1,4})\s+(.+?)\s*$")
FENCE = re.compile(r"\s*(```|~~~)")
RULER = re.compile(r"[-*_]{3,}\s*$|\|[\s:|-]+\|\s*$")  # 分隔線、表格的 |---|
BULLET = re.compile(r"(?:[-*+>]|\d+[.)])\s+")
TICKED = re.compile(r"\[[xX]\]")
UNTICKED = re.compile(r"\[ \]")
CROSSED = re.compile(r"~~.*?~~", re.S)
BUT = re.compile(r"但|還|仍|只|未|除了|剩|尚")  # 劃掉之後又寫這些，就是沒做完
NOTHING = re.compile(r"[（(]?(?:目前)?(?:沒有|無)[）)。.\s]*")


@dataclass
class Section:
    """一個段落，包含底下的小標題。

    start 到 end 是整段；own_end 是第一個小標題之前，也就是這個標題自己的內容。
    lines 是標題下面的原文；taken 是已經分到別種的小標題，它們的內容不再算在這一段。
    """

    title: str
    level: int
    start: int
    end: int
    own_end: int
    lines: list[str]
    taken: list[Section] = field(default_factory=list)

    @property
    def entries(self) -> list[str]:
        """每一條的原文。"""
        numbered = enumerate(self.lines, self.start + 1)
        gone = [(other.start, other.end) for other in self.taken]
        return _entries([x for n, x in numbered if not any(a <= n <= b for a, b in gone)])

    @property
    def own_entries(self) -> list[str]:
        """這個標題自己的條目，不含底下小標題的。"""
        return _entries(self.lines[: self.own_end - self.start])

    @property
    def active(self) -> list[str]:
        """還有效的條目，不含已經劃掉或打勾的。"""
        return [x for x in self.entries if not is_finished(x) and not HINT.match(x)]

    @property
    def empty(self) -> bool:
        """沒有內容，或只寫「無」。"""
        return all(NOTHING.fullmatch(entry.strip()) for entry in self.entries)

    def covers(self, other: Section) -> bool:
        """另一個段落是不是在這一段裡面。

        Args:
            other: 另一個段落。
        """
        return self is not other and self.start <= other.start and other.end <= self.end


HINT = re.compile(r"無[（(]若有")  # 範本留著的格式說明，不是一件事


def is_finished(entry: str) -> bool:
    """這一條是不是整條都做完了。

    「~~問題~~：昨天修好」算做完；「~~問題~~ 只修了一半」不算。

    Args:
        entry: 一條的原文。
    """
    if UNTICKED.search(entry):
        return False  # 自己打勾了，但底下還有沒打勾的
    if TICKED.match(entry):
        return True
    if not re.match(r"\**~~", entry):
        return False
    left = CROSSED.sub("", entry).lstrip(" *：:")
    return not BUT.search(re.split(r"[。；;（(\n]", left)[0])  # 只看第一句，後面多半是補充說明


def _entries(lines: list[str]) -> list[str]:
    # 沒有縮排的每一行都算一條，表格和一般段落也不漏掉；縮排的跟著上一條
    found: list[str] = []
    for line in lines:
        if not line.strip() or RULER.match(line):
            continue
        if line[0].isspace() and found:
            found[-1] += "\n" + line.rstrip()
        else:
            found.append(BULLET.sub("", line.strip(), count=1))
    return found


def _headings(lines: list[str]) -> list[tuple[int, int, str]]:
    found, fence = [], ""
    for number, line in enumerate(lines):
        if mark := FENCE.match(line):
            # 同一行就關起來的（```指令```）不是區塊的開頭
            if not fence and mark[1] not in line[mark.end() :]:
                fence = mark[1]
            elif fence == mark[1]:
                fence = ""
        elif not fence and (match := HEADING.match(line)):
            found.append((number, len(match[1]), match[2]))
    return found


def read(path: Path) -> list[Section]:
    """讀出全部段落。

    Args:
        path: Markdown 檔，UTF-8。

    Returns:
        依出現順序排的段落；小標題自己也是一個段落。
    """
    lines = path.read_text(encoding="utf-8-sig", errors="replace").split("\n")
    heads = _headings(lines)
    sections = []
    for index, (number, level, title) in enumerate(heads):
        later = heads[index + 1 :]
        end = next((n for n, other, _ in later if other <= level), len(lines))
        own_end = later[0][0] if later else len(lines)
        sections.append(Section(title, level, number + 1, end, own_end, lines[number + 1 : end]))
    return sections


def preamble(path: Path) -> tuple[list[str], int]:
    """讀第一個標題之前的內容；整份都沒有標題就是全部。

    Args:
        path: Markdown 檔，UTF-8。

    Returns:
        (條目, 最後一行的行號)。
    """
    lines = path.read_text(encoding="utf-8-sig", errors="replace").split("\n")
    heads = _headings(lines)
    last = heads[0][0] if heads else len(lines)
    return _entries(lines[:last]), last


def shorten(text: str, width: int) -> str:
    """把一行縮短；有縮短一定看得出來。

    Args:
        text: 一行的原文。
        width: 最多幾個字。

    Returns:
        去掉粗體和連結網址的文字；被截斷的結尾是「…」。
    """
    plain = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text).replace("**", "").strip()
    return plain[:width].rstrip() + "…" if len(plain) > width else plain
