"""Obsidian 駕駛艙：沒有就建立，已經有的只加一行連結。"""

from __future__ import annotations

import shutil
from pathlib import Path

from wrapup import settings
from wrapup.textfile import TextFile

from .spec import Spec


def place(vault: Path, spec: Spec) -> Path:
    """駕駛艙的位置。

    Args:
        vault: Obsidian 庫。
        spec: 專案基本資料。
    """
    return vault / settings.NOTES / f"{spec.name}-駕駛艙.md"


def ensure(vault: Path, spec: Spec, text: str) -> str:
    """建立駕駛艙；已經有的先備份，再加一行連到文件地圖。

    Args:
        vault: Obsidian 庫。
        spec: 專案基本資料。
        text: 新駕駛艙的內容。

    Returns:
        做了什麼，給人看的。
    """
    path = place(vault, spec)
    home = f"{settings.NOTES}/{spec.name}-地圖/00 文件地圖"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))
        return f"建立了 {path}"
    if home in path.read_text(encoding="utf-8"):
        return f"原本就有，沒有動：{path}"
    settings.LOGS.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, settings.LOGS / f"建專案前-{path.name}")
    doc = TextFile(path)
    first = next((n for n, x in enumerate(doc.lines) if x.startswith("## ")), len(doc.lines))
    doc.insert(first, [f"- [[{home}|文件地圖]]", ""])
    path.write_bytes("\n".join(doc.lines).encode("utf-8"))
    return f"原本就有，只加了一行文件地圖的連結：{path}"
