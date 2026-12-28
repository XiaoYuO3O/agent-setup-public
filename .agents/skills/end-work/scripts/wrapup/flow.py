"""收工的先後順序：檢查 → 寫交接單 → 地圖和卡片 → 提交 → 推送 → 駕駛艙 → iPhone。

提交前任何一步沒過，就把這次寫的檔還原。提交後的步驟失敗只回報，不影響已經做好的提交。
"""

from __future__ import annotations

import datetime
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from . import cards, checks, cockpit, gitrepo, handoff, phone, safety, settings
from .errors import StopError
from .settings import Project
from .summary import Summary
from .textfile import TextFile

Say = Callable[[str], None]
MAX_HANDOFF = 10_000


@dataclass
class Options:
    """要提交哪些檔、要不要推、是不是只預覽。"""

    only: list[str] = field(default_factory=list)
    everything: bool = False
    push: bool = False
    dry: bool = False


def _choose_files(root: Path, options: Options) -> tuple[set[str], list[str]]:
    """(使用者指定要提交的檔, 目前全部沒提交的檔)。"""
    dirty = gitrepo.changed(root)
    if missing := [name for name in options.only if name not in dirty]:
        raise StopError(f"--only 裡這些檔沒有改動：{missing}")
    if not options.everything:
        return set(options.only), dirty
    tasks = sorted((root / "docs/agent-tasks").glob("*.md"))
    if busy := [
        t.name for t in tasks if re.search(r"(?m)^status:\s*claimed", t.read_text(encoding="utf-8"))
    ]:
        raise StopError(f"別的 Agent 正在做 {busy}，不能用 --all，請用 --only 列出檔案")
    return set(dirty), dirty


def _check(project: Project, say: Say, log: Say) -> None:
    results = checks.run_all(project)
    failed = [r for r in results if r.code]
    say(f"  檢查 {len(results)} 項，{len(results) - len(failed)} 項過")
    for r in results:
        log(f"$ {r.command}\n{safety.mask(r.output)}\n[結束碼 {r.code}，{r.seconds:.0f} 秒]")
    for r in failed:
        tail = "\n      ".join(safety.mask(r.output).strip().split("\n")[-12:])
        say(f"  沒過（{r.code}）：{r.command}\n      {tail}")
    if failed:
        raise StopError("檢查沒過，什麼都沒寫")


def _message(summary: Summary) -> str:
    body = "\n".join(item.split("\n")[0][:120] for item in summary.done[:6])
    return f"{summary.title}\n\n{body}\n\nCo-Authored-By: {summary.signature}\n"


def _write_and_commit(
    project: Project, summary: Summary, docs: list[TextFile], chosen: set[str], say: Say
) -> tuple[str, int]:
    root = project.path
    picture = TextFile(root / cards.PICTURE) if (root / cards.PICTURE).is_file() else None
    try:
        for doc in docs:
            doc.save()
        if cards.available(root):
            ok, text = cards.check_map(root)
            if not ok:
                raise StopError(f"文件地圖沒過：\n{text}")
            ok, text = cards.write_cards(root, project.vault)
            if not ok:
                say(f"  卡片沒更新（不影響提交）：\n{text}")
        names = chosen | {doc.path.relative_to(root).as_posix() for doc in docs}
        safety.scan(root, names, project.guard(), project.max_bytes)
        # 全貌圖每次重寫；內容沒變也要 add，不然換行不同會一直顯示成有改動
        return gitrepo.commit(
            root, sorted(names) + ([cards.PICTURE] if picture else []), _message(summary)
        )
    except (StopError, OSError):
        gitrepo.unstage(root)
        for doc in [*docs, *([picture] if picture else [])]:
            doc.restore()
        say("  已把這次寫的檔還原，沒有提交")
        raise


def _update_cockpit(
    project: Project, vault: Path, title: str, day: str, note: str, say: Say
) -> None:
    path = cockpit.locate(project.path, vault)
    if not path:
        say("  駕駛艙沒寫：找不到（Google 雲端硬碟可能沒開）")
        return
    try:
        count = cockpit.add_line(path, title, day, note, settings.LOGS)
    except (StopError, OSError) as error:
        say(f"  駕駛艙沒寫：{error}")
        return
    reminder = "，超過 30 條該歸檔了" if count > cockpit.MAX_ITEMS else ""
    say(f"  駕駛艙加了一行（進度 {count} 條{reminder}）")


def _update_phone(project: Project, vault: Path, say: Say) -> None:
    target = project.phone or settings.phone_vault()
    if not target.is_dir():
        say("  iPhone：還沒設定好，略過")
        return
    try:
        plan = phone.copy(vault, target, settings.LOGS / "iPhone")
    except (StopError, OSError) as error:
        say(f"  iPhone 沒更新：{error}")
        return
    say(f"  iPhone：更新 {len(plan.write)} 個，共 {len(plan.cards)} 個檔，核對一致")


def wrap_up(project: Project, summary: Summary, options: Options, say: Say, log: Say) -> None:
    """做完一次收工。

    Args:
        project: 專案設定。
        summary: 這次的摘要。
        options: 要提交哪些檔、要不要推。
        say: 印給 AI 和使用者看的函式，內容要短。
        log: 寫進紀錄檔的函式，放完整輸出。

    Raises:
        StopError: 任何一步不符合條件。提交前停下時，檔案會還原。
    """
    root, day = project.path, datetime.date.today().isoformat()
    # 摘要會寫進駕駛艙（Google 雲端）和 GitHub，先確認沒有金鑰和個資
    reasons = project.guard().reasons(summary.raw.replace(summary.signature, ""))
    if safety.SECRET.search(summary.raw):
        reasons.append("疑似金鑰")
    if reasons:
        raise StopError(f"摘要裡有{'、'.join(reasons)}，不能上雲")
    branch, behind, _ = gitrepo.position(root)
    if behind:
        raise StopError(f"遠端比這台新 {behind} 筆，先更新再收工")
    chosen, dirty = _choose_files(root, options)
    if options.push and not safety.is_private(root):
        raise StopError("遠端不是私有 repo（或查不到），不推")
    _check(project, say, log)

    docs = handoff.apply(root, summary, day)
    mine = {doc.path.relative_to(root).as_posix() for doc in docs}
    safety.scan(root, chosen, project.guard(), project.max_bytes)
    left = [name for name in dirty if name not in chosen | mine]
    if already := sorted(mine & set(dirty) - chosen):
        say(f"  注意：{already} 原本就有沒提交的改動，會一起提交")
    if options.dry:
        say(f"  會寫：{sorted(mine)}")
        say(f"  會提交：{sorted(chosen | mine)}")
        say(f"  不放：{len(left)} 個 {left[:5]}")
        return

    head, count = _write_and_commit(project, summary, docs, chosen, say)
    say(f"  提交 {head}：{count} 個檔；沒放的 {len(left)} 個" + (f" {left[:5]}" if left else ""))
    if options.push:
        gitrepo.push(root, branch)
        say("  已推到私有 GitHub，線上和本機一致")
    vault = project.vault or settings.find_vault()
    _update_cockpit(
        project,
        vault,
        summary.headline,
        day,
        f"`{head}`{'，已推' if options.push else '，還沒推'}",
        say,
    )
    _update_phone(project, vault, say)
    if (size := len((root / "handoff.md").read_text(encoding="utf-8"))) > MAX_HANDOFF:
        say(f"  提醒：交接單 {size} 字，超過 1 萬字，該瘦身了")
