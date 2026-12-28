"""把改過的全域技能同步到各處，再放進 chezmoi（私有的 dotfiles）。"""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path
from typing import Callable

from . import gitrepo, safety
from .errors import StopError
from .privacy import Guard
from .settings import UTF8, Project

Say = Callable[[str], None]


def _script(repo: Path, name: str, *args: str) -> str:
    done = subprocess.run(
        [sys.executable, f"scripts/{name}", *args],
        cwd=repo,
        env={**os.environ, **UTF8},
        capture_output=True,
        encoding="utf-8",
        errors="replace",
    )
    if done.returncode:
        raise StopError(f"{name} 沒過：\n{(done.stdout + done.stderr).strip()[-900:]}")
    return done.stdout


def _local_targets(repo: Path) -> list[Path]:
    """本機的技能資料夾清單以 sync_skills.py 為準，不另外抄一份。"""
    spec = importlib.util.spec_from_file_location("sync_skills", repo / "scripts/sync_skills.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.default_targets(local_only=True)


def _chezmoi(*args: str) -> str:
    done = subprocess.run(
        ["chezmoi", *args], capture_output=True, encoding="utf-8", errors="replace"
    )
    if done.returncode:
        raise StopError(f"chezmoi {args[0]} 失敗：{done.stderr.strip()[-400:]}")
    return done.stdout


def _add_to_chezmoi(
    files: list[Path], names: list[str], message: str, guard: Guard, say: Say
) -> None:
    source = Path(_chezmoi("source-path").strip())
    branch, behind, _ = gitrepo.position(source)
    if behind or gitrepo.changed(source):
        raise StopError("dotfiles 落後遠端，或有還沒提交的東西，先處理掉再同步")
    if not safety.is_private(source):
        raise StopError("dotfiles 不是私有 repo（或查不到），不推")
    _chezmoi("add", *map(str, files))
    changed = gitrepo.changed(source)
    if not changed:
        say("  chezmoi：沒有變動")
        return
    if odd := [f for f in changed if not any(f"/skills/{name}/" in f for name in names)]:
        raise StopError(f"dotfiles 出現不該有的變動，沒有提交：{odd[:5]}")
    safety.scan(source, set(changed), guard)
    head, count = gitrepo.commit(source, changed, message)
    gitrepo.push(source, branch)
    say(f"  chezmoi：提交 {head}（{count} 個檔），已推到私有 dotfiles")


def sync(project: Project, names: list[str], signature: str, go: bool, say: Say) -> None:
    """把技能同步到各處和 chezmoi。

    Args:
        project: 放全域技能的專案。
        names: 這次改到的技能。
        signature: 模型名字和 email，寫進提交訊息。
        go: False 只預覽。
        say: 印結果的函式。

    Raises:
        StopError: 找不到技能、各處內容不一致，或 dotfiles 有別的變動。
    """
    repo = project.path
    if go and not signature:
        raise StopError("要用 --sign 寫出是哪個 AI 做的")
    if missing := [n for n in names if not (repo / ".agents/skills" / n / "SKILL.md").is_file()]:
        raise StopError(f"找不到這些技能：{missing}")
    for line in _script(repo, "sync_skills.py", *(["--apply"] if go else [])).splitlines():
        if "新增=" in line:
            say("  " + line.strip())
    if not go:
        return
    _script(repo, "check_skills.py", "--check-sync")
    say("  各處技能內容一致")
    folders = [target / name for target in _local_targets(repo) for name in names]
    files = [
        p
        for folder in folders
        for p in sorted(folder.rglob("*"))
        if p.is_file() and "__pycache__" not in p.parts
    ]
    message = f"chore(skills): 同步 {'、'.join(names)}\n\nCo-Authored-By: {signature}\n"
    _add_to_chezmoi(files, names, message, project.guard(), say)
