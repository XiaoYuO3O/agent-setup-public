"""提交，以及建立私有的 GitHub repo。"""

from __future__ import annotations

from pathlib import Path

from wrapup import gitrepo, safety
from wrapup.errors import StopError
from wrapup.privacy import Guard
from wrapup.process import run

from . import docmap
from .journal import Journal
from .spec import Spec


def author_ready(spec: Spec) -> None:
    """Git 有沒有設定作者。

    Args:
        spec: 專案基本資料。

    Raises:
        StopError: 還沒設定，提交會失敗。
    """
    here = spec.root if spec.root.is_dir() else Path.home()
    for key in ("user.name", "user.email"):
        if not gitrepo.git(here, "config", key, check=False).strip():
            raise StopError(f"Git 還沒設定 {key}，請先用 git config --global 設定作者")


def account() -> str:
    """這台電腦登入的 GitHub 帳號；沒有 gh 或沒登入就是空的。"""
    done = run(["gh", "config", "get", "user", "-h", "github.com"], timeout=20, cwd=Path.home())
    return done.out.strip() if done.code == 0 else ""


def commit(spec: Spec, journal: Journal, signature: str) -> str:
    """只提交這支程式放的檔。

    Args:
        spec: 專案基本資料。
        journal: 這支程式放了哪些檔。
        signature: Co-Authored-By 那一行的署名，可以是空的。

    Returns:
        做了什麼，給人看的。

    Raises:
        StopError: 檔案裡有金鑰或個資，或 git 沒辦法提交。
    """
    waiting = gitrepo.changed(spec.root)
    names = [name for name in journal.names if name in waiting and (spec.root / name).is_file()]
    if not names:
        return "沒有新的檔要提交"
    safety.scan(spec.root, set(names), Guard())
    message = f"chore({spec.repo}): 初始化專案骨架、門禁與文件地圖\n"
    if signature:
        message += f"\nCo-Authored-By: {signature}\n"
    version, count = gitrepo.commit(spec.root, names, message)
    journal.close(docmap.unfinished(spec.root))
    return f"提交 {version}，{count} 個檔"


def create_private(spec: Spec, owner: str) -> str:
    """建立私有 repo，確認真的是私有才推上去。

    Args:
        spec: 專案基本資料。
        owner: GitHub 帳號。

    Returns:
        repo 的網址。

    Raises:
        StopError: 已經有遠端、有不能上傳的內容、建立失敗，或查不到它是私有的。
    """
    root, full = spec.root, f"{owner}/{spec.repo}"
    url = f"https://github.com/{full}"
    safety.scan_history(root, Guard())  # 推上去的是全部歷史，不只這次的提交
    origin = gitrepo.git(root, "remote", "get-url", "origin", check=False).strip()
    if not origin:
        done = run(["gh", "repo", "create", full, "--private"], root, timeout=60)
        if done.code:
            raise StopError(f"GitHub repo 沒有建成：{done.text.strip()[-300:]}")
        gitrepo.git(root, "remote", "add", "origin", f"{url}.git")
    elif origin.removesuffix(".git") != url or gitrepo.online_has_commits(root) is not False:
        raise StopError(f"已經有遠端 {origin}，請改用收工程式推送")
    if not safety.is_private(root):
        raise StopError(f"查不到 {full} 是私有的，沒有推上去；請先到 GitHub 確認")
    branch = gitrepo.git(root, "branch", "--show-current").strip()
    gitrepo.push(root, branch)
    gitrepo.git(root, "fetch", "-q", "origin")
    gitrepo.git(root, "branch", "-q", f"--set-upstream-to=origin/{branch}")
    return url
