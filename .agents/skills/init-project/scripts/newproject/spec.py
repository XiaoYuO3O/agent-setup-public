"""一個新專案的基本資料，以及名稱合不合用。"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from wrapup.errors import StopError

REPO = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
BAD_NAME = re.compile(r'[\\/:*?"<>|#^\[\]\n]')  # 不能當檔名或 Obsidian 連結的字
MAX_NAME = 50
MAX_GOAL = 300


@dataclass(frozen=True)
class Spec:
    """使用者決定的事，其他都由程式算出來。

    name 是給人看的名稱，用在文件和 Obsidian；repo 是資料夾和 GitHub 用的英文代號。
    traits 是屬性：kb 知識庫、edu 教育、files 有大檔要放雲端、loop 自動修復、mcp 專案 MCP。
    """

    name: str
    repo: str
    goal: str
    root: Path
    scale: str = "lightweight"
    traits: frozenset[str] = field(default_factory=frozenset)

    def check(self) -> None:
        """名稱不能用就停。

        Raises:
            StopError: 說明是哪一項、要怎麼改。
        """
        if not REPO.fullmatch(self.repo):
            raise StopError(f"英文代號要全小寫、用 - 連接，例如 my-project；現在是「{self.repo}」")
        if BAD_NAME.search(self.name) or self.name != self.name.strip(" .") or not self.name:
            raise StopError(
                f"專案名稱不能有 / : * ? # [ ] 這類符號，前後不能有空白：「{self.name}」"
            )
        if len(self.name) > MAX_NAME:
            raise StopError(f"專案名稱太長，最多 {MAX_NAME} 個字")
        if not self.goal.strip() or "\n" in self.goal or len(self.goal) > MAX_GOAL:
            raise StopError(f"目標要寫成一段話（{MAX_GOAL} 字內）：解決誰的什麼問題、交付什麼")
