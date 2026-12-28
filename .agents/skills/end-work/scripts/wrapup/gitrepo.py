"""所有 git 動作。不用 force、stash、切分支，也不碰沒有指定的檔。"""

from __future__ import annotations

import re
import subprocess
import time
from pathlib import Path

from .errors import StopError
from .process import Done, run

ONLINE_SECONDS = 60
RETRY_SECONDS = 3
QUIET = {"GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"}  # 不要跳登入視窗卡住
BUSY = re.compile(r"cannot lock ref|incorrect old value|could not be updated|\.lock\b", re.I)
UTF16 = (b"\xff\xfe", b"\xfe\xff")  # 這種編碼的開頭記號
UNFINISHED = (
    "MERGE_HEAD",
    "CHERRY_PICK_HEAD",
    "REVERT_HEAD",
    "BISECT_START",
    "rebase-apply",
    "rebase-merge",
    "sequencer",
)

FROM_STDIN = ("--pathspec-from-file=-", "--pathspec-file-nul")  # 檔名從標準輸入給


def git(root: Path, *args: str, check: bool = True, stdin: str | None = None) -> str:
    """執行一個 git 指令。

    Args:
        root: 專案資料夾。
        *args: git 後面的參數。
        check: 失敗時要不要停。
        stdin: 要傳進去的文字。

    Returns:
        指令印出的文字。

    Raises:
        StopError: check 是 True 而且指令失敗，或 git 根本打不開。
    """
    # 用位元組傳，免得 Windows 把換行改成 CRLF
    data = stdin.encode("utf-8") if stdin is not None else None
    # literal：檔名裡的 [ ] * 就是字，不是萬用字元，不然會看錯檔
    command = ["git", "--literal-pathspecs", "-c", "core.quotepath=false", *args]
    try:
        done = subprocess.run(command, cwd=root, input=data, capture_output=True)
    except OSError as error:
        raise StopError(f"git 沒辦法在這裡執行：{error}") from error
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
    first = not git(root, "rev-parse", "--verify", "-q", "HEAD", check=False).strip()
    # 還沒有任何提交時沒有 HEAD 可以比，放進暫存區的就都是新的
    since = ("--cached",) if first else ("HEAD",)
    edited = _names(git(root, "diff", *since, "--name-only", "-z"))
    return sorted({*edited, *_names(git(root, "ls-files", "-z", "-o", "--exclude-standard"))})


def _is_plain(data: bytes) -> bool:
    return b"\0" not in data and data[:2] not in UTF16


def _decode(data: bytes) -> str:
    # PowerShell 常存成 UTF-16；字和字中間夾著 \0，金鑰檢查會比不到
    if data[:2] in UTF16:
        return data.decode("utf-16", "ignore")
    return data.decode("utf-8", "ignore").replace("\0", "")


def added_lines(root: Path, name: str) -> list[str]:
    """列出一個檔這次新增的行；新檔，或 git 沒辦法一行一行比的檔，就是整份。

    Args:
        root: 專案資料夾。
        name: 相對路徑。

    Returns:
        新增的行。
    """
    data = (root / name).read_bytes()
    if _is_plain(data) and git(root, "ls-files", "--", name).strip():
        # 使用者的 git 可能設了顏色、別的比對工具，或把檔案標成二進位；
        # 那樣輸出就不是「+」開頭，金鑰檢查會全部漏掉
        plain = ("--text", "--no-color", "--no-ext-diff", "--no-textconv")
        lines = git(root, "diff", *plain, "HEAD", "--", name).split("\n")
        return [line for line in lines if line.startswith("+")]
    return _decode(data).split("\n")


def upstream(root: Path) -> str:
    """找目前分支對應的遠端分支。

    Args:
        root: 專案資料夾。

    Returns:
        完整名稱，例如 refs/remotes/origin/main；沒設定或已經不見就是空的。
    """
    branch = git(root, "branch", "--show-current").strip()
    if not branch:
        return ""
    # 不用 rev-parse @{u}：遠端分支不見時，它會把「@{u}」原樣印出來，像是有找到
    form = "--format=%(upstream)|%(upstream:track,nobracket)"
    name, _, track = git(root, "for-each-ref", form, f"refs/heads/{branch}").strip().partition("|")
    return "" if track == "gone" else name


def distance(root: Path) -> tuple[int, int]:
    """和遠端分支差幾個提交。先 fetch 才會準。

    Args:
        root: 專案資料夾。

    Returns:
        (落後, 領先)；沒有對應的遠端分支就是 (0, 0)。
    """
    name = upstream(root)
    if not name:
        return 0, 0
    behind, ahead = git(root, "rev-list", "--left-right", "--count", f"{name}...HEAD").split()
    return int(behind), int(ahead)


def _online(root: Path, *args: str) -> Done:
    return run(["git", *args], root, timeout=ONLINE_SECONDS, env=QUIET)


def fetch(root: Path) -> str:
    """抓遠端的最新紀錄，不動工作樹。

    Args:
        root: 專案資料夾。

    Returns:
        失敗的原因，成功就是空的。
    """
    done = _online(root, "fetch", "-q")
    if done.code and BUSY.search(done.text):  # 別的視窗剛好也在抓同一個 repo，等一下就好
        time.sleep(RETRY_SECONDS)
        done = _online(root, "fetch", "-q")
    if not done.code:
        return ""
    text = re.sub(r"//[^/@\s]+@", "//", done.text.strip())  # 網址裡可能有帳密
    return text[-300:] or f"結束碼 {done.code}"


def online_has_commits(root: Path) -> bool | None:
    """遠端有沒有任何分支。

    Args:
        root: 專案資料夾。

    Returns:
        有或沒有；問不到是 None，不能當成沒有。
    """
    if git(root, "for-each-ref", "--count=1", "refs/remotes").strip():
        return True  # 以前抓下來過，不用連網就知道
    for remote in git(root, "remote").split():
        done = _online(root, "ls-remote", "--heads", remote)
        if done.code:
            return None
        if done.out.strip():
            return True
    return False


def tracked_name(root: Path) -> str:
    """目前分支設定要對應的遠端分支，不管現在還在不在。

    Args:
        root: 專案資料夾。

    Returns:
        例如 main；沒設定就是空的。
    """
    branch = git(root, "branch", "--show-current").strip()
    merge = git(root, "config", f"branch.{branch}.merge", check=False) if branch else ""
    return merge.strip().replace("refs/heads/", "", 1)


def vanished(root: Path) -> bool:
    """遠端分支是不是已經被刪掉。要在 fetch 成功之後馬上問。

    git 抓遠端時不會清掉本機的舊紀錄，看起來會像「和遠端一致」。

    Args:
        root: 專案資料夾。
    """
    record = root / git(root, "rev-parse", "--git-path", "FETCH_HEAD").strip()
    name = tracked_name(root)
    if not name or not record.is_file():
        return False
    return f"branch '{name}' of " not in record.read_text(encoding="utf-8", errors="replace")


def unfinished(root: Path) -> list[str]:
    """有沒有做到一半的 git 動作（合併、rebase、bisect 等）。

    Args:
        root: 專案資料夾。

    Returns:
        git 留下的記號，沒有就是空的。
    """
    folder = root / git(root, "rev-parse", "--git-dir").strip()
    return [name for name in UNFINISHED if (folder / name).exists()]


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
    # 沒有對應遠端分支的新分支沒有東西可以比，離線也能提交
    if tracked_name(root) and (problem := fetch(root)):
        raise StopError(f"抓遠端沒有成功：{problem}")
    return (branch, *distance(root))


def is_clean(root: Path, name: str) -> bool:
    """這個檔是不是已經提交過，而且之後沒有改過。

    Args:
        root: 專案資料夾。
        name: 相對路徑。
    """
    tracked = git(root, "ls-files", "--", name).strip()
    return bool(tracked) and not git(root, "status", "--porcelain", "--", name).strip()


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
    listed = "\0".join(names)
    try:
        git(root, "add", *FROM_STDIN, stdin=listed)
        count = len(_names(git(root, "diff", "--cached", "--name-only", "-z")))
        git(root, "commit", "-q", "-F", "-", stdin=message)
    except StopError:
        # 提交前的 Hook 或簽章失敗時，把這批檔退出暫存；不然下次會以為是別人放的
        git(root, "reset", "-q", *FROM_STDIN, stdin=listed, check=False)
        raise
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
