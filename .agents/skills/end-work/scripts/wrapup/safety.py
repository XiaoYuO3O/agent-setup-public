"""擋住不該提交或不該推送的東西。

規則來自實驗室須知：Repo 只放程式碼和設定檔；金鑰、真名、個資不進 GitHub，私有的也不行。
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

from . import gitrepo
from .errors import StopError
from .privacy import Guard
from .settings import MAX_BYTES

SECRET = re.compile(
    r"AIza[\w-]{30}|gh[pousr]_\w{30}|github_pat_\w{20}|sk-[\w-]{20}|hf_\w{25}"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY|xox[bp]-\w{10}"
    r"|(?:password|密碼|api[_-]?key|token|secret)\s*[:=]\s*[\"'`][\w-]{12,}",
    re.I,
)
# 只看最上層：遊戲模組的 src/main/resources/data/ 這類路徑是程式碼，不是資料集。
BANNED_DIR = re.compile(r"^(data|models|datasets|checkpoints)/")
BANNED_SUFFIX = re.compile(
    r"\.(safetensors|gguf|ggml|pt|pth|ckpt|onnx|bin|h5|npy|npz|faiss"
    r"|db|sqlite3?|db-wal|db-shm|sqlite3?-wal|sqlite3?-shm|dump|bak"
    r"|zip|7z|rar|tar|tgz|gz|wav|mp3|m4a|flac|mp4|mov|pem|key|p12|log)$",
    re.I,
)
ENV_FILE = re.compile(r"(^|/)\.env(\.(?!example$|sample$|template$).+)?$", re.I)


def mask(text: str) -> str:
    """把疑似金鑰的行遮住，紀錄檔才不會留下金鑰。

    Args:
        text: 準備寫進紀錄檔的文字。

    Returns:
        遮住後的文字，其他行不變。
    """
    return "\n".join(
        "[這行疑似有金鑰，已遮住]" if SECRET.search(x) else x for x in text.split("\n")
    )


def _problems(root: Path, name: str, max_bytes: int, guard: Guard) -> list[str]:
    if BANNED_DIR.search(name) or BANNED_SUFFIX.search(name) or ENV_FILE.search(name):
        return [f"{name}（這類檔案不進 Git）"]
    path = root / name
    if not path.is_file():
        return []
    added = gitrepo.added_lines(root, name)
    found = []
    if path.stat().st_size > max_bytes:
        found.append(f"{name}（超過 {max_bytes / 1_000_000:g} MB）")
    if hits := sum(bool(SECRET.search(line)) for line in added):
        found.append(f"{name}（{hits} 行疑似金鑰）")
    if reasons := guard.reasons("\n".join([name, *added])):
        found.append(f"{name}（{'、'.join(reasons)}）")
    return found


def scan(root: Path, names: set[str], guard: Guard, max_bytes: int = MAX_BYTES) -> None:
    """檢查準備提交的檔，只看這次新增的行。

    Args:
        root: 專案資料夾。
        names: 準備提交的檔，相對於專案資料夾。
        guard: 個資檢查。
        max_bytes: 單檔大小上限。

    Raises:
        StopError: 有任何一個檔不能提交。訊息只寫檔名和原因，不印出內容。
    """
    problems = [p for name in sorted(names) for p in _problems(root, name, max_bytes, guard)]
    if problems:
        raise StopError("這些檔不能提交：\n  " + "\n  ".join(problems))


def scan_history(root: Path, guard: Guard) -> None:
    """第一次推送前，檢查全部的提交；推上去的是整段歷史，刪掉的檔也看得到。

    Args:
        root: 專案資料夾。
        guard: 個資檢查。

    Raises:
        StopError: 歷史裡有不能上傳的東西。訊息只寫檔名和原因，不印出內容。
    """
    # --text：git 當成二進位的檔也要逐行看；-m：合併時才加進來的內容也要看
    plain = ("--text", "--no-color", "--no-ext-diff", "--no-textconv", "--no-prefix")
    log = gitrepo.git(root, "log", "-p", "-m", "--format=", *plain, "HEAD")
    found: dict[str, set[str]] = {}
    name = ""
    for line in log.replace("\0", "").split("\n"):
        if line.startswith("+++ "):
            name = line[4:].strip().strip('"')
            if BANNED_DIR.search(name) or BANNED_SUFFIX.search(name) or ENV_FILE.search(name):
                found.setdefault(name, set()).add("這類檔案不進 Git")
        elif line.startswith("+"):
            if SECRET.search(line):
                found.setdefault(name, set()).add("疑似金鑰")
            found.setdefault(name, set()).update(guard.reasons(line))
    if bad := {name: reasons for name, reasons in found.items() if reasons}:
        lines = [f"{name}（{'、'.join(sorted(reasons))}）" for name, reasons in sorted(bad.items())]
        raise StopError("以前的提交裡有不能上傳的東西，沒有推送：\n  " + "\n  ".join(lines))


def is_private(root: Path) -> bool:
    """確認推送目標是私有的 GitHub repo。

    Args:
        root: 專案資料夾。

    Returns:
        查得到而且確定是私有才是 True；查不到一律當成不是。
    """
    url = gitrepo.git(root, "remote", "get-url", "--push", "origin", check=False).strip()
    match = re.search(r"github\.com[/:]([^/\s]+/[^/\s]+?)(?:\.git)?/?$", url)
    if not match:
        return False
    answer = subprocess.run(
        ["gh", "repo", "view", match[1], "--json", "isPrivate", "--jq", ".isPrivate"],
        capture_output=True,
        encoding="utf-8",
        errors="replace",
    )
    return answer.stdout.strip() == "true"
