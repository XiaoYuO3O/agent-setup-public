"""開工健檢：資料夾放對地方、.git 沒有壞。只看不改。"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from pathlib import Path

from wrapup import gitrepo
from wrapup.errors import StopError
from wrapup.places import in_cloud
from wrapup.process import crashed, run_python

LOCK_SECONDS = 30  # 比這個新的鎖定檔，多半是別的程式正在用
DOCTOR = "scripts/workspace_doctor.py"
PREFIX = re.compile(r"^\[[^\]]*\]\s*")
WARNING = re.compile(r"\[(提醒|注意|警告|FAIL|WARN\w*|!+)\]", re.I)
MOVED = re.compile(r"已搬|搬到|搬家|moved to", re.I)


@dataclass
class Health:
    """健檢結果。

    blocks 有東西就不能開始工作；unusable 是連讀都不該讀，因為 .git 壞了或位置不對。
    """

    unusable: bool = False
    blocks: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _is_old(path: Path, limit: float) -> bool:
    try:
        return path.stat().st_mtime < limit
    except FileNotFoundError:  # 剛找到就被別的程式收掉了，那就不是殘留的
        return False


def _old_locks(root: Path) -> list[str]:
    folders = {
        (root / gitrepo.git(root, "rev-parse", option).strip()).resolve()
        for option in ("--git-dir", "--git-common-dir")
    }
    limit = time.time() - LOCK_SECONDS
    return sorted(
        {
            path.as_posix()
            for folder in folders
            for path in folder.rglob("*.lock")
            if "hooks" not in path.relative_to(folder).parts and _is_old(path, limit)
        }
    )


def _check_head(root: Path, health: Health) -> None:
    if gitrepo.git(root, "rev-parse", "--verify", "-q", "HEAD", check=False).strip():
        return
    online = gitrepo.online_has_commits(root)
    if online:
        health.blocks.append("本機沒有任何提交，但遠端有：.git 可能壞了，先問使用者再修")
    elif online is None:
        health.blocks.append("本機沒有任何提交，也問不到遠端，不能確定 .git 有沒有壞")
    else:
        health.warnings.append("這個分支還沒有任何提交")


def _run_doctor(root: Path, health: Health) -> None:
    script = root / DOCTOR
    if not script.is_file():
        return
    # 遠端由 sync.py 統一抓，健檢不用再抓一次；有些專案的舊版沒有這個參數
    offline = "--offline" in script.read_text(encoding="utf-8", errors="ignore")
    code, text = run_python(root, DOCTOR, *(["--offline"] if offline else []), timeout=120)
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if code == 2:
        blocks = [x for x in lines if x.startswith("[阻擋]")] or lines[-5:]
        health.blocks += [PREFIX.sub("", x) for x in blocks]
    elif code not in (0, 1) or crashed(text):
        health.warnings.append(f"專案的健檢程式沒有跑成（結束碼 {code}）：{' '.join(lines[-2:])}")
    for line in lines:
        # 沒提交的檔由 sync.py 列出檔名，這裡不重複
        if WARNING.match(line) and "未提交" not in line:
            health.warnings.append(PREFIX.sub("", line))


def _new_place(root: Path) -> str:
    for path in sorted(root.glob("已搬家*.md")):
        return f"；請看 {path.name} 寫的新位置"
    for name in ("handoff.md", "ANTIGRAVITY.md"):
        path = root / name
        text = path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""
        if line := next((x.strip() for x in text.splitlines() if MOVED.search(x)), ""):
            return f"；{name} 寫著：{line[:200]}"
    return "；先看規則檔有沒有寫新位置，沒有才問使用者要不要搬到本機"


def _git_trouble(root: Path) -> str:
    try:
        inside = gitrepo.git(root, "rev-parse", "--is-inside-work-tree", "--show-prefix")
    except StopError as error:
        return f"git 讀不懂這個資料夾，先問使用者再修：{error}"
    answer = inside.split("\n")
    if answer[0].strip() != "true":
        return "git 說這裡不是工作資料夾，.git 可能壞了，先問使用者再修"
    if answer[1].strip():
        # git 會略過壞掉的 .git，一路往上找到別的專案，之後的動作就會做在那邊
        return "這裡的 .git 壞了，git 找到的是上層的另一個專案，先問使用者再修"
    return ""


def check(root: Path) -> Health:
    """做一次健檢。

    Args:
        root: 專案資料夾。

    Returns:
        不能開工的原因，和要留意的事。
    """
    health = Health()
    if not (root / ".git").exists():
        health.warnings.append("這個資料夾不是 Git 專案，沒辦法和遠端同步")
        return health
    if in_cloud(root):
        health.blocks.append(f"專案和 .git 放在雲端硬碟，會被同步弄壞：{root}{_new_place(root)}")
        health.unusable = True
        return health
    if trouble := _git_trouble(root):
        health.blocks.append(trouble)
        health.unusable = True
        return health
    if locks := _old_locks(root):
        health.blocks.append(f"有殘留的 Git 鎖定檔，確認沒有別的程式在用再處理：{locks[:5]}")
    _check_head(root, health)
    health.unusable = bool(health.blocks)
    if not health.unusable:
        _run_doctor(root, health)
    return health
