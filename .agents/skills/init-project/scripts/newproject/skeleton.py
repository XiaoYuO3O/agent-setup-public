"""用範本做出一份完整骨架。先做在暫存資料夾，確定沒問題才放進專案。"""

from __future__ import annotations

import sys
from pathlib import Path

from wrapup.errors import StopError
from wrapup.process import run

from . import fill
from .place import INSTALLER, STARTER
from .spec import Spec

FLAGS = {"kb": "--with-kb", "loop": "--with-loop", "mcp": "--with-mcp"}
KB_FOLDERS = ("Clipping", "創作庫", "知識庫")


def build(spec: Spec, facts: fill.Facts, setup: Path, folder: Path) -> list[str]:
    """在暫存資料夾做出骨架，空格都填好。

    Args:
        spec: 專案基本資料。
        facts: 帳號、日期這些填空要用的事實。
        setup: 設定專案。
        folder: 暫存資料夾。

    Returns:
        全部檔案的相對路徑。

    Raises:
        StopError: 安裝程式失敗，或範本有沒填到的空格。
    """
    flags = [flag for trait, flag in FLAGS.items() if trait in spec.traits]
    command = [sys.executable, "-B", str(setup / INSTALLER), "--target", str(folder)]
    done = run([*command, "--scale", spec.scale, *flags], setup, timeout=60)
    if done.code:
        raise StopError(f"範本沒有裝成：{done.text.strip()[-600:]}")
    names = sorted(x.relative_to(folder).as_posix() for x in folder.rglob("*") if x.is_file())
    for name in (x for x in names if x.endswith(".md")):
        path = folder / name
        text = fill.fill(name, path.read_text(encoding="utf-8"), spec, facts)
        path.write_bytes(text.encode("utf-8"))
    return names


def cockpit(spec: Spec, facts: fill.Facts, setup: Path) -> str:
    """填好駕駛艙的內容。

    Args:
        spec: 專案基本資料。
        facts: 填空要用的事實。
        setup: 設定專案。

    Returns:
        整份筆記。
    """
    text = (setup / STARTER / "cockpit.md").read_text(encoding="utf-8")
    return fill.fill("cockpit.md", text, spec, facts)
