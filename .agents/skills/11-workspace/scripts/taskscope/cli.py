"""讀指令列。"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .check import run_fixture, run_real
from .report import Report
from .tasks import TASKS_REL


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("task", nargs="?", type=Path, help="任務單路徑（docs/agent-tasks/*.md）")
    ap.add_argument("--base", help="另比對 BASE...HEAD 之間提交改到的檔")
    ap.add_argument("--staged", action="store_true", help="只比對已暫存的檔（取代工作樹狀態）")
    ap.add_argument(
        "--accept",
        action="store_true",
        help="派單者驗收：只比對 --base..--head 之間提交訊息含 task_id 的提交，不看工作樹",
    )
    ap.add_argument(
        "--head",
        help="--accept 的範圍終點（預設 HEAD；派單者已有含 task_id 的後續提交時，填受派者最後一個提交）",
    )
    ap.add_argument(
        "--all-claimed", action="store_true", help="檢查所有 claimed 任務單的 write_scope 交集"
    )
    ap.add_argument(
        "--static", action="store_true", help="驗證任務單格式＋claimed 交集，不看 git 狀態"
    )
    ap.add_argument(
        "--list",
        action="store_true",
        help="開工用：列出 open／claimed 任務單，並做 --all-claimed 檢查",
    )
    ap.add_argument("--tasks-dir", type=Path, help=f"任務單資料夾（預設 <repo>/{TASKS_REL}）")
    ap.add_argument("--repo", type=Path, help="repo 位置（預設目前目錄）")
    ap.add_argument("--fixture-dir", type=Path, help="以假資料取代真實任務單與 git 輸出")
    args = ap.parse_args(argv)
    if not (args.task or args.all_claimed or args.static or args.list or args.fixture_dir):
        ap.error("要給任務單路徑，或 --list／--all-claimed／--static／--fixture-dir 其中之一")
    if args.static and (args.task or args.base or args.staged):
        ap.error("--static 不看 git 狀態，不能和任務單、--base、--staged 一起用")
    if (args.base or args.staged) and not args.task:
        ap.error("--base／--staged 要搭配任務單路徑")
    if args.accept and not (args.task and args.base) or args.accept and args.staged:
        ap.error("--accept 要搭配任務單路徑與 --base，且不能和 --staged 一起用")
    if args.head and not args.accept:
        ap.error("--head 只能和 --accept 一起用")
    rep = Report()
    if args.fixture_dir:
        run_fixture(args.fixture_dir, rep)
        title = "check_scope --fixture-dir"
    else:
        run_real(args, rep)
        title = "check_scope --static" if args.static else "check_scope"
    rep.print(title)
    return rep.code()
