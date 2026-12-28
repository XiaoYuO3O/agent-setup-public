"""專案放在哪裡，範本從哪裡來。"""

from __future__ import annotations

import os
import stat
from collections.abc import Iterable
from pathlib import Path

from wrapup import gitrepo, places
from wrapup.errors import StopError

SETUP = "agent-setup"
FORMER = "antigravity-agent-setup"  # 2026-12-29 前的名字；有的電腦資料夾還沒改名
STARTER = "templates/project-starter"
INSTALLER = "scripts/init_project_harness.py"


def default_root(repo: str) -> Path:
    """專案預設放在本機的 Projects 資料夾。

    Args:
        repo: 英文代號。
    """
    return Path.home() / "Projects" / repo


def setup_repo() -> Path:
    """找設定專案，範本和安裝程式都在裡面。

    Returns:
        設定專案的資料夾。

    Raises:
        StopError: 這台電腦沒有。
    """
    given = os.environ.get("AGENT_SETUP_REPO")
    spots = [Path(given)] if given else []
    spots.append(Path(__file__).resolve().parents[5])
    spots += [Path.home() / "Projects" / name for name in (SETUP, FORMER)]
    for spot in spots:
        if (spot / INSTALLER).is_file() and (spot / STARTER).is_dir():
            return spot
    raise StopError(f"找不到 {SETUP}，範本在裡面；請先 clone 到 {Path.home() / 'Projects'}")


def check(root: Path) -> list[str]:
    """看這個位置能不能放專案。只看不改。

    Args:
        root: 專案資料夾，可以還不存在。

    Returns:
        要讓使用者知道的事。

    Raises:
        StopError: 位置不能用，或裡面有做到一半的 git 動作。
    """
    if places.in_cloud(root):
        raise StopError(
            f"{root} 在雲端硬碟裡。雲端會一個檔一個檔同步 .git，容易弄壞；請放本機的 Projects"
        )
    if root.exists() and not root.is_dir():
        raise StopError(f"{root} 是一個檔案，不是資料夾")
    if outer := next((x for x in root.parents if (x / ".git").exists()), None):
        raise StopError(f"{outer} 已經是 Git 專案，不能在裡面再建一個")
    if not root.is_dir():
        return []
    if inner := [x.parent.name for x in root.glob("*/.git")]:
        raise StopError(f"裡面已經有別的 Git 專案：{'、'.join(inner)}，請先問使用者要不要整併")
    if (root / ".git").is_file():
        raise StopError(f"{root} 是另一個 Git 專案的分身（worktree 或子模組），請到主要的資料夾做")
    if not (root / ".git").exists():
        count = sum(1 for _ in root.iterdir())
        return [f"資料夾已經有 {count} 個項目但還沒用 Git；只補缺少的檔，原本的不動也不提交"] * (
            count > 0
        )
    if not gitrepo.git(root, "branch", "--show-current").strip():
        raise StopError("現在不在任何分支上，提交了也會找不到；請先切到要用的分支")
    if doing := gitrepo.unfinished(root):
        raise StopError(f"有做到一半的 git 動作：{'、'.join(doing)}")
    if gitrepo.git(root, "diff", "--cached", "--name-only").strip():
        raise StopError("暫存區有別人放的東西，先問使用者要不要提交")
    return ["已經是 Git 專案：原地補齊，不重新建立、不改以前的提交"]


def is_link(path: Path) -> bool:
    """是不是捷徑型的資料夾：符號連結，或 Windows 的 junction。

    Args:
        path: 要看的路徑，可以不存在。
    """
    try:
        found = path.lstat()
    except OSError:
        return False
    # is_junction() 要 Python 3.12 才有
    mount = getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", None)
    tag = getattr(found, "st_reparse_tag", None)
    return stat.S_ISLNK(found.st_mode) or (mount is not None and tag == mount)


def check_targets(root: Path, names: Iterable[str]) -> None:
    """動手前先看每個檔放不放得進去，免得做到一半才停。

    Args:
        root: 專案資料夾，可以還不存在。
        names: 要放的檔。

    Raises:
        StopError: 會寫到專案外面、同名但種類不對，或會被 .gitignore 忽略。
    """
    names = list(names)
    for name in names:
        path = root / name
        for folder in [x for x in path.parents if root in x.parents]:
            if is_link(folder):
                raise StopError(f"{folder} 是連到別處的捷徑，檔案會寫到專案外面；請先處理掉")
            if folder.exists() and not folder.is_dir():
                raise StopError(f"{folder} 是一個檔案，但這裡要放資料夾；請先改名")
        if is_link(path) or path.is_dir():
            raise StopError(f"{path} 已經是資料夾或捷徑，但這裡要放檔案；請先改名")
    if (root / ".git").is_dir():
        fresh = [name for name in names if not (root / name).exists()]
        text = "\0".join(fresh)
        # check-ignore 不支援 gitrepo 預設的 literal 模式，要關掉，不然它會出錯而看起來像「沒有」
        words = ("--no-literal-pathspecs", "check-ignore", "-z", "--stdin")
        ignored = gitrepo.git(root, *words, stdin=text, check=False)
        if hidden := [x for x in ignored.split("\0") if x]:
            raise StopError(
                f"專案的 .gitignore 會忽略這些檔，先改 .gitignore：{'、'.join(hidden[:5])}"
            )
