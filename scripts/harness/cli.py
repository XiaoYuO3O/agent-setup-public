"""讀指令、印結果。"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from .install import install_project_files
from .plan import SCALES
from .verify import verify_project_harness

TEMPLATE = Path(__file__).resolve().parents[2] / "templates" / "project-starter"
STRUCTURE = "scripts/check_structure.py"
STRUCTURE_CONFIG = "scripts/structure.config.json"


def _parse(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="把新專案骨架和雙平台門禁補進專案，已經有的檔一律不覆蓋。"
    )
    parser.add_argument("--target", type=Path, required=True, help="專案資料夾")
    parser.add_argument("--template-dir", type=Path, default=TEMPLATE, help="範本資料夾")
    parser.add_argument("--scale", choices=SCALES, default="lightweight", help="專案規模")
    parser.add_argument("--harness-only", action="store_true", help="只補門禁，不裝說明文件")
    parser.add_argument("--with-kb", action="store_true", help="知識庫專案的唯讀規則和資料夾")
    parser.add_argument("--with-loop", action="store_true", help="加上 scripts/run_loop.py")
    parser.add_argument("--with-mcp", action="store_true", help="加上 .mcp.example.json")
    parser.add_argument("--python-cmd", help="Hook 裡啟動 Python 的指令，預設依作業系統")
    parser.add_argument("--dry-run", action="store_true", help="只看會新增哪些檔")
    parser.add_argument("--verify-only", action="store_true", help="只檢查，不改檔")
    parser.add_argument("--json", action="store_true", dest="as_json", help="印成 JSON")
    return parser.parse_args(argv)


def _record_old_code(target: Path) -> str:
    # 舊專案剛裝上分工檢查時，原本就太大的檔要先記成舊帳，不然收尾 Hook 會一直擋
    if (target / STRUCTURE_CONFIG).exists() or not (target / ".git").exists():
        return ""
    done = subprocess.run(
        [sys.executable, "-B", "-X", "utf8", str(target / STRUCTURE), "--init"],
        cwd=target,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
    )
    return (done.stdout + done.stderr).strip()


def _print_defects(defects: list[str], good: str, bad: str) -> None:
    if not defects:
        print(f"[PASS] {good}（0 項缺陷）。")
        return
    print(f"[FAIL] {bad} {len(defects)} 項：")
    print(*(f"  {number}. {text}" for number, text in enumerate(defects, 1)), sep="\n")


def _print_report(report: dict[str, Any]) -> None:
    head, verb = ("[DRY-RUN]", "預計新增") if report["dry_run"] else ("[INIT]", "已建立")
    files = report["would_create"] or report["created"]
    folders = report["would_create_dirs"] or report["created_dirs"]
    where = f"scale={report['scale']}, python_cmd={report['python_cmd']}"
    print(f"{head} 目標：{report['target_dir']}（{where}）")
    print(f"  {verb}檔案（{len(files)}）：{files}")
    if folders:
        print(f"  {verb}目錄：{folders}")
    print(f"  已存在跳過（{len(report['skipped'])}）：{report['skipped']}")
    if report.get("structure"):
        print(f"  程式分工檢查：{report['structure']}")


def _verify_only(args: argparse.Namespace, target: Path) -> int:
    defects = verify_project_harness(target, args.scale, args.with_kb)
    if args.as_json:
        answer = {
            "mode": "verify-only",
            "target_dir": str(target),
            "scale": args.scale,
            "passed": not defects,
            "defects": defects,
        }
        print(json.dumps(answer, ensure_ascii=False, indent=2))
    else:
        _print_defects(defects, f"{target} 通過專案門禁檢核", f"{target} 門禁缺漏或異常")
    return 1 if defects else 0


def main(argv: list[str] | None = None) -> int:
    """程式進入點。

    Args:
        argv: 指令參數；None 就用命令列的。

    Returns:
        結束碼，0 是成功而且門禁齊全。
    """
    if hasattr(sys.stdout, "reconfigure"):  # Windows 終端機預設不是 UTF-8，印中文會壞
        sys.stdout.reconfigure(encoding="utf-8")
    args = _parse(argv)
    target = args.target.resolve()
    if args.verify_only:
        return _verify_only(args, target)
    report = install_project_files(
        target_dir=target,
        template_dir=args.template_dir.resolve(),
        scale=args.scale,
        harness_only=args.harness_only,
        with_kb=args.with_kb,
        with_loop=args.with_loop,
        with_mcp=args.with_mcp,
        python_cmd=args.python_cmd,
        dry_run=args.dry_run,
    )
    defects: list[str] = []
    if not args.dry_run:
        if STRUCTURE in report["created"]:
            report["structure"] = _record_old_code(target)
        defects = verify_project_harness(target, args.scale, args.with_kb)
        report |= {"verify_passed": not defects, "defects": defects}
    if args.as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        _print_report(report)
        if not args.dry_run:
            _print_defects(defects, "專案門禁檢核通過", "專案門禁檢核發現")
    return 1 if defects else 0
