"""讀指令、印結果。"""

from __future__ import annotations

import argparse
import sys

from wrapup.errors import StopError

from . import flow, locate, report

HELP = """看健檢、和遠端同步、列出還沒結束的事。

  start.py                 目前資料夾的專案
  start.py <專案>          專案清單裡的名字，或資料夾路徑

只有「工作樹乾淨、純粹落後遠端」時會自動更新（快轉），其他情況只回報、不改任何檔。
結束碼：0 可以開工；1 程式沒跑成；2 有阻擋，先處理再開工。
"""


def main(argv: list[str] | None = None) -> int:
    """程式進入點。

    Args:
        argv: 指令參數；None 就用命令列的。

    Returns:
        結束碼，意思見說明。
    """
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(
        description=HELP, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("project", nargs="?", default=".")
    args = parser.parse_args(argv)
    try:
        result = flow.start(locate.project_root(args.project))
    except StopError as reason:
        print(f"[停下] {reason}")
        return 1
    print("\n".join(report.render(result)))
    return 2 if result.health.blocks else 0
