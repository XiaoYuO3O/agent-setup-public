"""找專案資料夾、Obsidian 庫和駕駛艙。"""

from __future__ import annotations

import re
from pathlib import Path

from wrapup import cockpit, settings
from wrapup.errors import StopError
from wrapup.places import obsidian  # noqa: F401 - 開工的流程從這裡拿

COCKPIT_NAME = re.compile(r"[^\s/\\`\"'「『（(\[|<>]+-駕駛艙")
MENTIONED_IN = ("ANTIGRAVITY.md", "CLAUDE.md", "AGENTS.md", "handoff.md")


def project_root(name: str) -> Path:
    """把使用者給的名字或路徑變成專案資料夾。

    Args:
        name: 專案清單裡的名字，或資料夾路徑。

    Returns:
        有 .git 的那一層；都沒有就是給的資料夾。

    Raises:
        StopError: 清單裡沒有，也不是資料夾。
    """
    try:
        folder = settings.load_project(name).path
    except StopError:
        folder = Path(name).expanduser()
        if not folder.is_dir():
            raise
    folder = folder.resolve()
    if not folder.is_dir():
        raise StopError(f"專案資料夾不存在：{folder}")
    # 不問 git：.git 壞掉的時候 git 會答不出來，但這時最需要找得到它
    return next((p for p in (folder, *folder.parents) if (p / ".git").exists()), folder)


def cockpit_file(root: Path, vault: Path) -> Path | None:
    """找這個專案的駕駛艙，只看固定位置，不搜尋整個庫。

    Args:
        root: 專案資料夾。
        vault: Obsidian 庫。

    Returns:
        駕駛艙的位置，找不到是 None。
    """
    if found := cockpit.locate(root, vault):
        return found
    names = [f"{root.name}-駕駛艙"]
    for file in (root / name for name in MENTIONED_IN):  # 名字和資料夾不同時，規則檔會寫
        if file.is_file():
            names += COCKPIT_NAME.findall(file.read_text(encoding="utf-8", errors="replace"))
    paths = (vault / settings.NOTES / f"{name}.md" for name in names)
    return next((path for path in paths if path.is_file()), None)
