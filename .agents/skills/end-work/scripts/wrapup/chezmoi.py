"""呼叫 chezmoi（跨電腦同步設定的工具）。"""

from __future__ import annotations

import shutil
from pathlib import Path

from .errors import StopError
from .process import run


def installed() -> bool:
    """這台電腦有沒有 chezmoi。"""
    return shutil.which("chezmoi") is not None


def call(*args: str) -> str:
    """執行一個 chezmoi 指令。

    Args:
        *args: chezmoi 後面的參數。

    Returns:
        一般輸出。它的警告印在錯誤輸出，不能混進來當成檔名或項目。

    Raises:
        StopError: 指令失敗。
    """
    done = run(["chezmoi", *args], Path.home(), timeout=120)
    if done.code:
        raise StopError(f"chezmoi {args[0]} 失敗：{done.text.strip()[-400:]}")
    return done.out


def source() -> Path:
    """放 dotfiles 的 Git 資料夾。

    Raises:
        StopError: 還沒設定過；這時 chezmoi 照樣會印出一個不存在的資料夾。
    """
    folder = Path(call("source-path").strip())
    if not folder.is_dir():
        raise StopError("chezmoi 有裝但還沒設定（沒有跑過 chezmoi init）")
    return folder
