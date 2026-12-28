"""從 Git 找出改了哪些檔。"""

from __future__ import annotations

import subprocess
from pathlib import Path

from .report import EnvError, Report


# ---------------------------------------------------------------- git
def git(root: Path, *args: str) -> str:
    try:
        r = subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise EnvError(f"執行 git {' '.join(args[:2])} 失敗：{type(exc).__name__}") from None
    if r.returncode != 0:
        msg = (r.stderr.strip().splitlines() or ["（無訊息）"])[0]
        raise EnvError(f"git {' '.join(args[:2])} 回 {r.returncode}：{msg}")
    return r.stdout


def git_toplevel(start: Path) -> Path:
    return Path(git(start, "rev-parse", "--show-toplevel").strip())


def changed_from_status(root: Path) -> list[tuple[str, str]]:
    out = git(root, "status", "--porcelain=v1", "-z", "--untracked-files=all", "--no-renames")
    items = []
    for entry in out.split("\0"):
        if len(entry) > 3:
            items.append((entry[3:], f"工作樹 {entry[:2].strip()}"))
    return items


def changed_from_staged(root: Path) -> list[tuple[str, str]]:
    out = git(root, "diff", "--cached", "--name-only", "-z", "--no-renames")
    return [(p, "已暫存") for p in out.split("\0") if p]


def changed_from_base(root: Path, base: str) -> list[tuple[str, str]]:
    try:
        git(root, "rev-parse", "--verify", "--quiet", f"{base}^{{commit}}")
    except EnvError:
        raise EnvError(f"--base {base} 不是這個 repo 裡的 commit") from None
    out = git(root, "diff", "--name-only", "-z", "--no-renames", f"{base}...HEAD")
    return [(p, f"{base} 之後的提交") for p in out.split("\0") if p]


def changed_from_task_commits(
    root: Path, base: str, head: str, task_id: str, rep: Report
) -> list[tuple[str, str]]:
    """派單者驗收：base..head 之間提交訊息含 task_id 的提交改到的檔；一筆都沒有就是沒查成。"""
    try:
        git(root, "rev-parse", "--verify", "--quiet", f"{base}^{{commit}}")
    except EnvError:
        raise EnvError(f"--base {base} 不是這個 repo 裡的 commit") from None
    try:
        git(root, "rev-parse", "--verify", "--quiet", f"{head}^{{commit}}")
    except EnvError:
        raise EnvError(f"--head {head} 不是這個 repo 裡的 commit") from None
    shas = git(
        root, "log", "--format=%H", "--fixed-strings", f"--grep={task_id}", f"{base}..{head}"
    ).split()
    if not shas:
        raise EnvError(
            f"{base}..{head} 之間沒有提交訊息含 {task_id} 的提交，無從驗收（受派者提交訊息要寫 task_id）"
        )
    rep.note(f"驗收 {len(shas)} 個含 {task_id} 的提交：{'、'.join(s[:7] for s in reversed(shas))}")
    items = []
    for sha in shas:
        out = git(
            root,
            "diff-tree",
            "--no-commit-id",
            "--name-only",
            "-r",
            "-z",
            "--no-renames",
            "--root",
            sha,
        )
        items += [(p, f"提交 {sha[:7]}") for p in out.split("\0") if p]
    return items
