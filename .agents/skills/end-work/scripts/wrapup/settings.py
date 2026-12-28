"""路徑和專案清單。私人的東西都放在 ~/.wrapup，不進 repo。"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

from .errors import StopError
from .privacy import Guard

HOME = Path(os.environ.get("WRAPUP_HOME") or Path.home() / ".wrapup")
LOGS = HOME / "紀錄"
IS_MAC = sys.platform == "darwin"
NOTES = "01-專案與主題 (Projects)"  # Obsidian 裡放駕駛艙和卡片的資料夾
MAX_BYTES = 1_000_000  # 實驗室規範：程式碼和設定檔不該超過這個大小
UTF8 = {"PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}


@dataclass
class Project:
    """一個專案的設定。

    checks 裡 `python` 開頭的用目前的 Python，`venv` 開頭的用 python 欄位指定的那支。
    name_hashes 是去識別化名單，只存雜湊值；name_ignore 是名單裡不用擋的編號。
    """

    path: Path
    checks: list[str]
    python: str = ""
    env: dict[str, str] = field(default_factory=dict)
    timeout: int = 600
    max_bytes: int = MAX_BYTES
    name_hashes: Path | None = None
    name_ignore: list[int] = field(default_factory=list)
    vault: Path | None = None
    phone: Path | None = None

    def guard(self) -> Guard:
        """這個專案的個資檢查。"""
        return Guard(self.name_hashes, self.name_ignore)


def find_vault() -> Path:
    """找 Google 雲端硬碟裡的 Obsidian 庫。

    Returns:
        庫的位置；都找不到就回傳預設位置，由呼叫的人判斷存不存在。
    """
    tail = "Ai agent/Obsidian Vault"
    if IS_MAC:
        for drive in sorted(Path.home().glob("Library/CloudStorage/GoogleDrive-*")):
            for name in ("My Drive", "我的雲端硬碟"):
                if (drive / name / tail).is_dir():
                    return drive / name / tail
    spots = [Path("G:/我的雲端硬碟") / tail, Path("G:/My Drive") / tail]
    return next((p for p in spots if p.is_dir()), spots[0])


def phone_vault() -> Path:
    """找出 iPhone 版 Obsidian 在 iCloud 裡的庫。

    Returns:
        庫的位置，不保證已經存在。
    """
    base = (
        "Library/Mobile Documents/iCloud~md~obsidian/Documents"
        if IS_MAC
        else "iCloudDrive/iCloud~md~obsidian"
    )
    return Path.home() / base / "手機卡片"


def load_project(name: str) -> Project:
    """讀專案設定。

    Args:
        name: 專案清單裡的名字。

    Returns:
        這個專案的設定。

    Raises:
        StopError: 還沒有專案清單，或沒有登記這個專案。
    """
    book_path = HOME / "projects.json"
    if not book_path.is_file():
        raise StopError(
            f"還沒有專案清單：{book_path}（格式見技能的 references/projects.example.json）"
        )
    book = json.loads(book_path.read_text(encoding="utf-8"))
    if name not in book:
        raise StopError(f"沒有登記「{name}」，請加進 {book_path}。有登記的：{'、'.join(book)}")
    raw = dict(book[name])
    raw["path"] = Path(raw["path"]).expanduser()
    for key in ("vault", "phone", "name_hashes"):
        if raw.get(key):
            raw[key] = Path(raw[key]).expanduser()
    return Project(**raw)
