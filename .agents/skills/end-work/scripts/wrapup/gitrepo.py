"""所有 git 動作。不用 force、stash、切分支，也不碰沒有指定的檔。"""

from __future__ import annotations

import subprocess
from pathlib import Path

from .errors import StopError


def git(root: Path, *args: str, check: bool = True, stdin: str | None = None) -> str:
    # 用位元組傳，免得 Windows 把換行改成 CRLF
    """執行一個 git 指令。

    Args:
        root: 專案資料夾。
        *args: git 後面的參數。
        check: 失敗時要不要停。
        stdin: 要傳進去的文字。

    Returns:
        指令印出的文字。

    Raises:
        StopError: check 是 True 而且指令失敗。
    """
    data = stdin.encode("utf-8") if stdin is not None else None
    done = subprocess.run(
        ["git", "-c", "core.quotepath=false", *args], cwd=root, input=data, capture_output=True
    )
    if check and done.returncode:
        raise StopError(
            f"git {args[0]} 失敗：{done.stderr.decode('utf-8', 'replace').strip()[-400:]}"
        )
    return done.stdout.decode("utf-8", "replace")


def _names(output: str) -> list[str]:
    return [name for name in output.split("\0") if name]


def changed(root: Path) -> list[str]:
    """列出所有還沒提交的檔，包含新檔。

    Args:
        root: 專案資料夾。

    Returns:
        排序過的相對路徑。
    """
    edited = _names(git(root, "diff", "HEAD", "--name-only", "-z"))
    return sorted({*edited, *_names(git(root, "ls-files", "-z", "-o", "--exclude-standard"))})


def added_lines(root: Path, name: str) -> list[str]:
    """列出一個檔這次新增的行；新檔就是整份。

    Args:
        root: 專案資料夾。
        name: 相對路徑。

    Returns:
        新增的行。
    """
    if git(root, "ls-files", "--", name).strip():
        return [
            line
            for line in git(root, "diff", "HEAD", "--", name).split("\n")
            if line.startswith("+")
        ]
    return (root / name).read_text(encoding="utf-8", errors="ignore").split("\n")


def position(root: Path) -> tuple[str, int, int]:
    """看目前在哪個分支、和遠端差多少。

    Args:
        root: 專案資料夾。

    Returns:
        (分支, 落後, 領先)。

    Raises:
        StopError: 不在分支上，或暫存區已經有東西。
    """
    branch = git(root, "branch", "--show-current").strip()
    if not branch:
        raise StopError("目前不在任何分支上")
    if git(root, "diff", "--cached", "--name-only").strip():
        raise StopError("暫存區已經有東西，先處理掉再收工")
    if not git(root, "rev-parse", "--abbrev-ref", "@{u}", check=False).strip():
        return branch, 0, 0
    git(root, "fetch", "-q")
    behind, ahead = git(root, "rev-list", "--left-right", "--count", "@{u}...HEAD").split()
    return branch, int(behind), int(ahead)


def commit(root: Path, names: list[str], message: str) -> tuple[str, int]:
    """只提交指定的檔。

    Args:
        root: 專案資料夾。
        names: 要提交的檔。
        message: 提交訊息。

    Returns:
        (短版本號, 檔數)。

    Raises:
        StopError: git 指令失敗。
    """
    git(root, "add", "--", *names)
    count = len(_names(git(root, "diff", "--cached", "--name-only", "-z")))
    git(root, "commit", "-q", "-F", "-", stdin=message)
    return git(root, "rev-parse", "--short", "HEAD").strip(), count


def unstage(root: Path) -> None:
    """清空暫存區，不動檔案內容。

    Args:
        root: 專案資料夾。
    """
    git(root, "reset", "-q", check=False)


def push(root: Path, branch: str) -> None:
    """推送並核對線上的版本。不用 force。

    Args:
        root: 專案資料夾。
        branch: 要推的分支。

    Raises:
        StopError: 推送被拒，或線上和本機不一致。
    """
    git(root, "push", "-q", "origin", branch)
    online = git(root, "ls-remote", "origin", f"refs/heads/{branch}").split("\t")[0]
    if online != git(root, "rev-parse", "HEAD").strip():
        raise StopError("推上去後，線上和本機不一致")
