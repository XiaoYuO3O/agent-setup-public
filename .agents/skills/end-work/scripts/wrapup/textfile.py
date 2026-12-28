"""改 Markdown 檔的共用工具：找段落、找條目、插入行，並保留原本的換行。"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Callable

ITEM = re.compile(r"(- |\d+\. )")


class TextFile:
    """一份 Markdown 檔，記得原本的內容和換行。"""

    def __init__(self, path: Path):
        self.path = path
        self.original = path.read_bytes()
        self.lines = self.original.decode("utf-8").split("\n")
        self.tail = "\r" if self.original.count(b"\r\n") * 2 > self.original.count(b"\n") else ""

    def insert(self, at: int, items: list[str]) -> None:
        """插入幾條文字，換行照原檔。

        Args:
            at: 插在第幾行前面。
            items: 每一條可以有好幾行。
        """
        self.lines[at:at] = [line + self.tail for item in items for line in item.split("\n")]

    def section(self, matches: Callable[[str], bool]) -> tuple[int, int] | None:
        """找第一個標題符合的 `##` 段落。

        Args:
            matches: 收到標題行，回傳是不是要找的。

        Returns:
            (標題行, 結束行)，找不到是 None。
        """
        heads = [i for i, line in enumerate(self.lines) if line.startswith("## ")] + [
            len(self.lines)
        ]
        return next(((a, b) for a, b in zip(heads, heads[1:]) if matches(self.lines[a])), None)

    def items(self, start: int, end: int) -> list[tuple[int, int]]:
        """找段落裡的每一條，包含底下縮排的行。

        Args:
            start: 段落的標題行。
            end: 段落的結束行。

        Returns:
            每一條的 (開始, 結束)。
        """
        found, i = [], start + 1
        while i < end:
            if not ITEM.match(self.lines[i]):
                i += 1
                continue
            j = i + 1
            while j < end and re.match(r"\s+\S", self.lines[j]):
                j += 1
            found.append((i, j))
            i = j
        return found

    def data(self) -> bytes:
        """目前的內容。

        Returns:
            可以直接寫進檔案的位元組。
        """
        return "\n".join(self.lines).encode("utf-8")

    def changed(self) -> bool:
        """內容和原檔不一樣才是 True。"""
        return self.data() != self.original

    def save(self) -> None:
        """寫回檔案。"""
        self.path.write_bytes(self.data())

    def restore(self) -> None:
        """還原成讀進來時的內容。"""
        self.path.write_bytes(self.original)
