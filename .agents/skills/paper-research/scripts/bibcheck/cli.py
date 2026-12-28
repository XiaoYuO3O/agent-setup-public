"""書目核對：把 research/antigravity_raw/D<n>.json 每筆來源，和官方紀錄比對標題、第一作者、年份。

官方紀錄：arXiv API、OpenAlex／Crossref（DOI）、ACL Anthology .bib、GitHub（gh api）、Google Patents、
其他網頁的 <title>。順便快取官方摘要，給審核時核對主張用。只做 GET，不送出任何資料。

用法（Windows 用 python，macOS 用 python3）：
  python -X utf8 bib_check.py                # 離線：只驗現存的 research/verify/bib_report.json；沒有來源檔就印用法回 0
  python -X utf8 bib_check.py --online       # 連網查官方紀錄，寫 research/verify/bib_report.json
  python -X utf8 bib_check.py --online --dir research/raw --out research/verify/bib_report.json
  python -X utf8 bib_check.py --self-test    # 離線假資料：每條規則各一筆故意不合格，斷言輸出含該規則訊息

結束碼：0 全部相符；1 有不符、查無或報告沒涵蓋／過期（列編號，交審核者重開原文判斷）；
2 沒查成（指定的檔案不存在、JSON 壞掉、連線全部失敗）——2 不得當成通過。
輸出只印 id_local、類型與數字，不印標題（完整比對內容在報告檔）。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Optional, Sequence

from .files import DEFAULT_REL_DIR, DEFAULT_REL_OUT, discover_files
from .lookup import run
from .selftest import self_test


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--self-test", action="store_true", help="跑自測（離線假資料）")
    ap.add_argument(
        "--online", action="store_true", help="連網查官方紀錄並寫報告（不加就只驗現存報告）"
    )
    ap.add_argument("--dir", type=Path, help=f"來源目錄（預設 {DEFAULT_REL_DIR.as_posix()}）")
    ap.add_argument("--out", type=Path, help=f"報告檔（預設 {DEFAULT_REL_OUT.as_posix()}）")
    return ap


def main(argv: Optional[Sequence[str]] = None, cwd: Optional[Path] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    args = build_parser().parse_args(argv)
    if args.self_test:
        return self_test(main)
    base = cwd or Path.cwd()

    def resolve(p: Optional[Path], default: Path) -> Path:
        p = p if p is not None else default
        return p if p.is_absolute() else base / p

    raw_dir, out = resolve(args.dir, DEFAULT_REL_DIR), resolve(args.out, DEFAULT_REL_OUT)
    if not argv:  # Stop hook 等不帶參數的呼叫：不連網；沒有來源檔或還沒核對就沒有東西要驗
        if not discover_files(raw_dir):
            print(
                f"[提示] 找不到 {DEFAULT_REL_DIR.as_posix()}/D<n>.json，沒有東西要驗（Exit 0）。"
                "用法：bib_check.py [--online] [--dir 目錄] [--out 報告] | --self-test"
            )
            return 0
        if not out.is_file():
            print(
                f"[提示] 有來源檔但還沒核對（沒有 {DEFAULT_REL_OUT.as_posix()}），沒有東西要驗（Exit 0）；"
                "核對請加 --online"
            )
            return 0
    return run(raw_dir, out, args.online)
