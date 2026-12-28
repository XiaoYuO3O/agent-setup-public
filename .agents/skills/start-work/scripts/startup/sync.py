"""抓遠端進度。只有工作樹乾淨、純粹落後時才快轉，其他情況只回報。"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from wrapup import gitrepo
from wrapup.errors import StopError


@dataclass
class State:
    """一個 Git 資料夾和遠端的狀態。

    broken 是更新做到一半失敗，資料夾裡混了遠端的內容，要先處理才能開工。
    """

    branch: str = ""
    behind: int = 0
    ahead: int = 0
    broken: bool = False
    dirty: list[str] = field(default_factory=list)
    pulled: list[str] = field(default_factory=list)
    waiting: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def _log(root: Path, span: str) -> list[str]:
    # 使用者的 git 可能設成顯示簽章，會多出不是提交的行
    form = ("--no-show-signature", "--format=%h %cs %s")
    return gitrepo.git(root, "log", *form, span).splitlines()


def _dirty(root: Path) -> list[str]:
    # 寫明要看新檔；有人會在設定裡關掉，那樣會把有新檔的資料夾當成乾淨
    return gitrepo.git(root, "status", "--porcelain", "--untracked-files=normal").splitlines()


def _head(root: Path, name: str = "HEAD") -> str:
    return gitrepo.git(root, "rev-parse", name).strip()


def _fast_forward(root: Path, state: State, target: str) -> None:
    before, problem = _head(root), ""
    try:
        # --no-overwrite-ignore：遠端新增的檔和本機被忽略的檔（例如 .env）同名時，寧可停下
        options = ("-q", "--ff-only", "--no-squash", "--no-overwrite-ignore")
        gitrepo.git(root, "merge", *options, target)
    except StopError as error:
        problem = str(error)
    state.dirty = _dirty(root)
    if _head(root) == _head(root, target):
        state.pulled, state.waiting, state.behind = _log(root, f"{before}..HEAD"), [], 0
        if state.dirty:
            more = "，子模組要跑 git submodule update" if (root / ".gitmodules").is_file() else ""
            state.notes.append(f"更新後多了沒提交的檔{more}")
    elif state.dirty:
        # 例如檔案正被別的程式開著：前面的檔已經換成遠端的，後面的還沒
        state.broken = True
        state.notes.append(f"更新到一半失敗。下面這些檔是遠端的半套內容，不是你改的：{problem}")
    else:
        state.notes.append(f"快轉沒有成功，維持原狀：{problem or '版本沒有前進'}")


def _why_not(root: Path, state: State) -> str:
    if state.dirty:
        return "有沒提交的檔"
    if state.ahead:
        return "本機和遠端各有新的提交"
    if marks := gitrepo.unfinished(root):
        return f"有做到一半的 git 動作（{'、'.join(marks)}）"
    return ""


def _no_upstream(root: Path) -> str:
    if name := gitrepo.tracked_name(root):
        return f"設定要對應的遠端分支 {name} 不見了，或這份只抓了別的分支，沒辦法比對"
    return "這個分支沒有對應的遠端分支"


def update(root: Path, may_pull: bool) -> State:
    """抓遠端並比對；允許而且安全時才快轉。

    Args:
        root: Git 資料夾。
        may_pull: 能不能自動快轉。

    Returns:
        比對和快轉的結果。
    """
    state = State(gitrepo.git(root, "branch", "--show-current").strip(), dirty=_dirty(root))
    if not gitrepo.git(root, "remote").strip():
        state.notes.append("沒有設定遠端")
        return state
    if problem := gitrepo.fetch(root):
        state.notes.append(f"抓遠端沒有成功，以下是本機的版本，可能不是最新：{problem}")
        may_pull = False
    elif gitrepo.vanished(root):
        state.notes.append(f"遠端分支 {gitrepo.tracked_name(root)} 已經被刪掉，沒有自動更新")
        may_pull = False
    if not state.branch:
        state.notes.append("目前不在任何分支上，沒有比對遠端")
        return state
    target = gitrepo.upstream(root)
    if not target:
        state.notes.append(_no_upstream(root))
        return state
    state.behind, state.ahead = gitrepo.distance(root)
    if not state.behind:
        return state
    state.waiting = _log(root, f"HEAD..{target}")
    if not may_pull:
        return state
    if reason := _why_not(root, state):
        state.notes.append(f"沒有自動更新，因為{reason}，要問使用者怎麼處理")
        return state
    _fast_forward(root, state, target)
    return state
