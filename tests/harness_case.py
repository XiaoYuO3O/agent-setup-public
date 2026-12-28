"""各檢查程式的測試共用的東西：載入要測的程式、建一個假的 Git 專案。"""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path
from types import ModuleType

REPO_ROOT = Path(__file__).resolve().parents[1]

# 跨平台編碼防呆：Windows 簡中/繁中語系（cp936/cp950）下子程序預設輸出非 UTF-8，
# 統一要求子程序以 UTF-8 輸出，並於 subprocess.run 明確以 UTF-8 解碼。
os.environ.setdefault("PYTHONIOENCODING", "utf-8")


def load_module(name: str, *parts: str) -> ModuleType:
    """載入專案裡的一個程式檔。

    Args:
        name: 載入後叫什麼名字。
        *parts: 從專案根目錄開始的路徑。
    """
    spec = importlib.util.spec_from_file_location(name, REPO_ROOT.joinpath(*parts))
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def init_temp_git_repo(repo_dir: Path) -> None:
    subprocess.run(["git", "init", "-b", "main"], cwd=repo_dir, check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.name", "TestBot"], cwd=repo_dir, check=True, capture_output=True
    )
    subprocess.run(
        ["git", "config", "user.email", "testbot@example.com"],
        cwd=repo_dir,
        check=True,
        capture_output=True,
    )


class FakeApiError(Exception):
    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code
