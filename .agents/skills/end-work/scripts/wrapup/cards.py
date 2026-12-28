"""文件地圖和 Obsidian 卡片：呼叫專案自己的 scripts/doc_map.py。"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from .settings import UTF8

PICTURE = "docs/MAP.svg"  # doc_map.py 每次都會重寫


def _doc_map(root: Path, *args: str) -> tuple[bool, str]:
    done = subprocess.run(
        [sys.executable, "scripts/doc_map.py", *args],
        cwd=root,
        env={**os.environ, **UTF8},
        capture_output=True,
        encoding="utf-8",
        errors="replace",
    )
    return done.returncode == 0, (done.stdout + done.stderr).strip()[-900:]


def available(root: Path) -> bool:
    """這個專案有沒有文件地圖程式。

    Args:
        root: 專案資料夾。
    """
    return (root / "scripts/doc_map.py").is_file()


def check_map(root: Path) -> tuple[bool, str]:
    """檢查每份文件都登記一次、沒有壞連結。

    Args:
        root: 專案資料夾。

    Returns:
        (有沒有過, 程式印出的最後一段)。
    """
    return _doc_map(root, "--check")


def write_cards(root: Path, vault: Path | None) -> tuple[bool, str]:
    """重新產生 Obsidian 卡片和全貌圖。

    Args:
        root: 專案資料夾。
        vault: Obsidian 庫；None 就讓程式自己找。

    Returns:
        (有沒有成功, 程式印出的最後一段)。
    """
    return _doc_map(root, "--cards", *(["--vault", str(vault)] if vault else []))
