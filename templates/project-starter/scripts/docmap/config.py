"""讀 docs/map.config.json。"""

from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

CONFIG = "docs/map.config.json"
NOTES = "01-專案與主題 (Projects)"  # Obsidian 裡放駕駛艙和卡片的資料夾


@dataclass
class Config:
    """一個專案的設定。必填 name、github、local、cockpit。

    name：地圖標題和卡片資料夾用的名稱。
    github：https://github.com/<帳號>/<repo>/blob/<分支>/；
        檔案裡不能寫帳號名的專案寫 origin/<分支>，網址從 git remote 讀。
    local：C:/Users/USER/Projects/<資料夾>/，寫死，別台電腦產生卡片時內容才會一樣。
    cockpit：駕駛艙筆記的檔名，不含 .md。
    outside：顯示名稱 → 同一層的其他筆記檔名。
    history：連出去的太多又都是舊的，不畫進關聯圖，也不靠它當路。
    exclude：不列、不讀的資料夾。
    local_only：刻意先不提交的檔，別台電腦沒有，不算錯。
    known_broken：[檔案, 連結]，凍結文件裡原本就壞的。
    """

    name: str
    github: str
    local: str
    cockpit: str
    outside: dict = field(default_factory=dict)
    start: str = "handoff.md"
    map: str = "docs/MAP.md"
    history: str = "handoff-歷史.md"
    max_steps: int = 3
    exclude: list = field(default_factory=lambda: ["data"])
    local_only: list = field(default_factory=list)
    known_broken: list = field(default_factory=list)

    @property
    def folder(self) -> str:
        """卡片資料夾，相對於 Obsidian 庫。"""
        return f"{NOTES}/{self.name}-地圖"

    def excluded(self, path: str) -> bool:
        """路徑是不是在不列、不讀的資料夾裡。

        Args:
            path: 專案內的路徑。
        """
        path = path.casefold() + "/"  # Data/ 和 data/ 在 Windows 是同一個資料夾
        return any(path.startswith(x.casefold().strip("/") + "/") for x in self.exclude)


def load(root: Path) -> Config:
    """讀設定檔。

    Args:
        root: 專案資料夾。

    Returns:
        這個專案的設定。
    """
    return Config(**json.loads((root / CONFIG).read_text(encoding="utf-8-sig")))


def web(root: Path, cfg: Config) -> str:
    """算出 GitHub 網頁的開頭。

    Args:
        root: 專案資料夾。
        cfg: 專案設定。

    Returns:
        接上檔案路徑就能開的網址開頭。

    Raises:
        SystemExit: 遠端不是 GitHub。
    """
    if cfg.github.startswith("https://"):
        return cfg.github
    remote, branch = cfg.github.split("/", 1)
    url = subprocess.run(
        ["git", "remote", "get-url", remote],
        cwd=root,
        capture_output=True,
        encoding="utf-8",
        check=True,
    ).stdout.strip()
    match = re.search(r"github\.com[/:]([^/\s]+/[^/\s]+?)(?:\.git)?/?$", url)
    if not match:
        raise SystemExit(f"[停下] {remote} 不是 GitHub 網址，請在 {CONFIG} 的 github 寫完整網址")
    return f"https://github.com/{match[1]}/blob/{branch}/"
