"""在 Obsidian 專案駕駛艙的進度段加一行。"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

from .errors import StopError
from .settings import IS_MAC, NOTES
from .textfile import TextFile

MAX_ITEMS = 30
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def locate(root: Path, vault: Path) -> Path | None:
    """找這個專案的駕駛艙。

    Args:
        root: 專案資料夾。
        vault: Obsidian 庫。

    Returns:
        駕駛艙的位置，找不到是 None。
    """
    conf = root / "docs/map.config.json"
    if not conf.is_file():
        return None
    name = json.loads(conf.read_text(encoding="utf-8")).get("cockpit")
    path = vault / NOTES / f"{name}.md"
    return path if name and path.is_file() else None


def progress(doc: TextFile) -> tuple[int, list[tuple[int, int]], bool] | None:
    """讀進度段。

    Args:
        doc: 駕駛艙。

    Returns:
        (標題行, 每一條的 (開始, 結束), 是不是新的在上面)；沒有進度段是 None。
    """
    section = doc.section(lambda head: bool(re.search("進度|里程碑|目前狀態", head)))
    if not section:
        return None
    items = doc.items(*section)
    dates = [m[0] for i, _ in items if (m := DATE.search(doc.lines[i]))]
    return section[0], items, len(dates) > 1 and dates[0] > dates[-1]


def add_line(path: Path, title: str, day: str, note: str, backup: Path) -> int:
    """在進度段加一行，放在日期比較新的那一頭；原檔先留一份。

    Args:
        path: 駕駛艙的位置。
        title: 這次做了什麼。
        day: 日期。
        note: 括號裡的補充，例如提交號。
        backup: 放原檔的資料夾。

    Returns:
        進度段現在有幾條。

    Raises:
        StopError: 找不到進度段落。
    """
    doc = TextFile(path)
    found = progress(doc)
    if not found:
        raise StopError(f"{path.name} 找不到進度段落")
    head, items, newest_first = found
    at = head + 1 if not items else items[0][0] if newest_first else items[-1][1]
    box = "[x] " if any("[x]" in doc.lines[i] for i, _ in items) else ""
    doc.insert(at, [f"- {box}**{day} ({'Mac' if IS_MAC else 'Win'})**：{title}（{note}）"])
    backup.mkdir(parents=True, exist_ok=True)
    (backup / f"{time.strftime('%Y%m%d-%H%M%S')} {path.name}").write_bytes(doc.original)
    doc.save()
    return len(items) + 1
