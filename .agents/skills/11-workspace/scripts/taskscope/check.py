"""改動有沒有超出範圍、認領中的任務有沒有重疊。"""

from __future__ import annotations

import argparse
from pathlib import Path

from .changes import (
    changed_from_base,
    changed_from_staged,
    changed_from_status,
    changed_from_task_commits,
    git_toplevel,
)
from .report import EnvError, Report
from .scope import SHARED_INDEX_FILES, entries_overlap, key, norm_path
from .tasks import TASKS_REL, Task, load_task, load_task_dir, print_list


def check_claimed_overlap(tasks: list[Task], rep: Report) -> None:
    claimed = [t for t in tasks if t.status == "claimed"]
    rep.note(
        f"任務單 {len(tasks)} 張，其中 claimed {len(claimed)} 張：{'、'.join(t.task_id for t in claimed) or '無'}"
    )
    for i, a in enumerate(claimed):
        for b in claimed[i + 1 :]:
            for ea in a.scope:
                for eb in b.scope:
                    if not entries_overlap(ea, eb):
                        continue
                    if not ea.is_dir and not eb.is_dir and key(ea.path) in SHARED_INDEX_FILES:
                        rep.note(
                            f"{a.task_id} 與 {b.task_id} 都列了共用索引 {ea.path}（一單一行，不判交集；"
                            "同一工作樹內勿同時改這個檔）"
                        )
                        continue
                    rep.fail(
                        f"{a.task_id} 與 {b.task_id} 的 write_scope 交集：{ea.path} ∩ {eb.path}"
                    )


def check_paths(task: Task, changed: list[tuple[str, str]], rep: Report) -> None:
    """changed：(路徑, 來源說明)。同一路徑多個來源只報一次。"""
    rep.note(
        f"{task.task_id}（status: {task.status}）write_scope：{'、'.join(e.path for e in task.scope)}"
    )
    seen: dict[str, tuple[str, list[str]]] = {}
    for path, src in changed:
        p = norm_path(path)
        if not p:
            continue
        seen.setdefault(key(p), (p, []))[1].append(src)
    rep.note(f"比對 {len(seen)} 個變更路徑")
    for p, srcs in seen.values():
        if any(e.covers(p) for e in task.scope):
            continue
        hint = [e.path for e in task.scope if not e.is_dir and key(p).startswith(key(e.path) + "/")]
        if hint:
            rep.note(
                f"write_scope 的 {hint[0]} 沒有結尾 /，視為單一檔案；要涵蓋整個資料夾請寫 {hint[0]}/"
            )
        rep.fail(f"{p} 不在 {task.task_id} 的 write_scope（{'、'.join(dict.fromkeys(srcs))}）")


# ---------------------------------------------------------------- 主流程
def run_fixture(fx: Path, rep: Report) -> None:
    try:
        task = load_task(fx / "task.md")
    except EnvError as exc:
        rep.env(str(exc))
        task = None
    listing = fx / "changed_paths.txt"
    if not listing.is_file():
        rep.env(f"假資料缺 {listing.name}（取代 git 輸出）")
    elif task is not None:
        lines = listing.read_text(encoding="utf-8-sig").splitlines()
        check_paths(
            task, [(ln, "假資料") for ln in lines if ln.strip() and not ln.startswith("#")], rep
        )
    tasks = load_task_dir(fx / "tasks", rep)
    if tasks is not None:
        check_claimed_overlap(tasks, rep)


def run_real(args: argparse.Namespace, rep: Report) -> None:
    try:
        root = git_toplevel(args.repo or Path.cwd())
    except EnvError as exc:
        rep.env(f"不在 git repo 內：{exc}")
        return
    if args.task:
        try:
            task = load_task(args.task)
            if args.accept:
                changed = changed_from_task_commits(
                    root, args.base, args.head or "HEAD", task.task_id, rep
                )
            else:
                changed = changed_from_staged(root) if args.staged else changed_from_status(root)
                if args.base:
                    changed += changed_from_base(root, args.base)
        except EnvError as exc:
            rep.env(str(exc))
        else:
            check_paths(task, changed, rep)
    if args.all_claimed or args.static or args.list:
        tasks = load_task_dir(args.tasks_dir or root / TASKS_REL, rep)
        if tasks is not None:
            if args.list:
                print_list(tasks)
            check_claimed_overlap(tasks, rep)
