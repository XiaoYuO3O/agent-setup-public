"""看 chezmoi 的設定庫（dotfiles）。只看，不套用也不快轉。"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from wrapup import chezmoi
from wrapup.errors import StopError

from . import sync


@dataclass
class Dotfiles:
    """設定庫的狀態。

    edited_here 是本機改過、還沒收進設定庫的項數；這時套用會用舊的蓋掉新的。
    newer_there 是只有設定庫比較新的項數。
    """

    state: sync.State
    edited_here: int = 0
    newer_there: int = 0


def look(busy: Path | None = None) -> Dotfiles | None:
    """看設定庫和遠端、和本機差多少。

    Args:
        busy: 正在開工的專案；它就是設定庫的話，不要兩邊同時抓遠端。

    Returns:
        設定庫的狀態；這台電腦沒有 chezmoi 是 None。
    """
    if not chezmoi.installed():
        return None
    try:
        source = chezmoi.source()
    except StopError as error:
        return Dotfiles(sync.State(notes=[str(error)]))
    if busy and source.resolve() == busy.resolve():
        found = Dotfiles(sync.State(notes=["就是正在開工的這個專案，見上面"]))
    else:
        found = Dotfiles(sync.update(source, may_pull=False))
    try:
        # 每行前兩格：第一格是本機改過沒，第二格是套用會不會動到
        marks = [line[:2] for line in chezmoi.call("status").splitlines() if line.strip()]
    except StopError as error:
        found.state.notes.append(f"本機和設定庫的差異沒查成：{error}")
        return found
    found.edited_here = sum(mark[0] != " " for mark in marks)
    found.newer_there = len(marks) - found.edited_here
    return found
