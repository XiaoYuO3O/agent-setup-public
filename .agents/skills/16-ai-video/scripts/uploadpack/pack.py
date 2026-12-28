"""一份上架包：文件內容、章節，和累積的檢查結果。"""

from __future__ import annotations

import re
from pathlib import Path

from .words import sections

NAMES = {True: "通過", False: "不通過", None: "要人看"}


def real_len(body):
    """這一節真正的內容有多少字：只有粗體小標的行、「待補／TODO」這種佔位字不算。"""
    keep = [x for x in body.splitlines() if not re.fullmatch(r"\s*\*\*[^*]+\*\*\s*", x)]
    return len(re.sub(r"\s|待補|TODO|todo|（待[^）]*）", "", "".join(keep)))


class Pack:
    """檢查時傳來傳去的東西。

    Attributes:
        folder: youtube/ 資料夾。
        text: metadata.md 的全文。
        results: 每筆是 (通過／不通過／要人看, 項目, 說明)。
    """

    def __init__(self, folder: Path, text: str) -> None:
        self.folder, self.text = folder, text
        self.sections = sections(text)
        self.results: list[tuple[str, str, str]] = []

    def find(self, *keys: str) -> list[tuple[str, str]]:
        """標題含有任何一個關鍵字的章節。"""
        return [(h, b) for h, b in self.sections if any(k.lower() in h.lower() for k in keys)]

    def add(self, ok: bool | None, item: str, msg: str = "") -> None:
        """記一筆結果；None 是程式查不了、要人看的。"""
        self.results.append((NAMES[ok], item, msg))
