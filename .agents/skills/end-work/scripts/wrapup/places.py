"""判斷位置：是不是在雲端硬碟裡、Obsidian 庫在哪。"""

from __future__ import annotations

import re
from pathlib import Path

from . import settings

CLOUD = re.compile(
    r"/(cloudstorage|googledrive-[^/]*|google drive|我的雲端硬碟|my drive|共用雲端硬碟"
    r"|shared drives|其他電腦|other computers|onedrive( - [^/]*)?"
    r"|dropbox( \([^/]*\))?|icloud ?drive|mobile documents)/",
    re.I,
)


def in_cloud(path: Path) -> bool:
    """資料夾是不是在雲端硬碟裡。

    Args:
        path: 要看的資料夾。
    """
    return bool(CLOUD.search(f"/{path.as_posix().strip('/')}/"))


def obsidian() -> tuple[Path | None, bool]:
    """找 Obsidian 庫，雲端的優先。

    Returns:
        (庫的位置, 是不是雲端那份)；這台電腦沒有就是 (None, False)。
    """
    cloud = settings.find_vault()
    if cloud.is_dir():
        return cloud, True
    backup = Path.home() / "Documents/Obsidian Vault"
    return (backup if backup.is_dir() else None), False
