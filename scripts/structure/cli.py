"""讀指令、決定順序、印結果。實際的檢查都在別的檔案。"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from . import config, debt, files
from .cycles import import_cycles
from .errors import swallowed
from .finding import Finding
from .size import long_files, long_functions
from .web import inline_code

ROOT = Path(__file__).resolve().parents[2]
CHECKS = {
    "檔案長度": long_files,
    "函式長度": long_functions,
    "網頁內嵌": inline_code,
    "循環引用": import_cycles,
    "吞掉錯誤": swallowed,
}
HELP = """檢查程式有沒有分工：一個檔只管一件事，壞一個部分不會拖垮全部。

  不加參數   檢查；有新的問題就是結束碼 1
  --init     第一次用：把現在就有的問題記成舊帳（已經有舊帳就不做）
  --shrink   修好一些之後，把舊帳改小；不會變大
"""


def _run(root: Path, cfg: config.Config, code: list[str]) -> tuple[list[Finding], list[str]]:
    # 一種檢查壞掉，其他照跑；但沒跑成的檢查要算沒通過，不能當作沒問題
    findings, broken = [], []
    for name, check in CHECKS.items():
        try:
            findings += check(root, cfg, code)
        except Exception as error:  # noqa: BLE001 - 哪種錯都不能拖垮其他檢查；會算沒通過
            broken.append(f"「{name}」沒有跑成，不能算通過：{type(error).__name__} {error}")
    return findings, broken


def _init(root: Path, cfg: config.Config, findings: list[Finding]) -> int:
    if config.is_recorded(root):
        print("已經記過舊帳了，不重記。修好的用 --shrink 改小；真的要新增，請使用者自己改設定檔。")
        return 1
    cfg.known = debt.record(findings)
    config.save(root, cfg)
    print(f"已把 {len(findings)} 項記成舊帳：{config.CONFIG}")
    return 0


def _loosened(root: Path, cfg: config.Config) -> list[str]:
    before = config.committed(root)
    found = debt.loosened(cfg, before) if before else []
    return [f"{text}（{config.CONFIG}；真的要放寬，請使用者自己提交這個檔）" for text in found]


def _report(code: list[str], cfg: config.Config, findings: list[Finding], broken: list[str]) -> int:
    new = debt.new_problems(findings, cfg.known)
    print(f"=== 程式分工：{'FAIL' if new or broken else 'PASS'} ===")
    print(*(f"  [FAIL] {text}" for text in broken), sep="\n", end="\n" if broken else "")
    for item in new:
        before = cfg.known.get(item.path, {}).get(item.kind)
        grown = f"（舊帳是 {before}，只能變少）" if before else ""
        print(f"  [FAIL] {item.path}：{item.text}{grown}")
    old = sum(len(kinds) for kinds in cfg.known.values())
    print(f"  {len(code)} 個程式檔；還有 {old} 項舊帳沒還；不看 {'、'.join(cfg.exclude) or '無'}")
    if not broken and debt.shrink(findings, cfg.known) != cfg.known:
        print("  [提醒] 有舊帳已經改善，跑 python scripts/check_structure.py --shrink 更新")
    return 1 if new or broken else 0


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    """程式進入點。

    Args:
        argv: 指令參數；None 就用命令列的。
        root: 專案資料夾。

    Returns:
        結束碼，0 是通過。
    """
    for stream in (sys.stdout, sys.stderr):  # Windows 終端機預設不是 UTF-8，印中文會壞
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(
        description=HELP, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--init", action="store_true")
    mode.add_argument("--shrink", action="store_true")
    args = parser.parse_args(argv)
    try:
        cfg = config.load(root)
        code = files.list_code(root, cfg)
    except (OSError, ValueError, TypeError, subprocess.CalledProcessError) as error:
        print(f"=== 程式分工：FAIL ===\n  [FAIL] 設定或檔案清單讀不到，不能算通過：{error}")
        return 1
    findings, broken = _run(root, cfg, code)
    if args.init and not broken:
        return _init(root, cfg, findings)
    if args.shrink and not broken:
        cfg.known = debt.shrink(findings, cfg.known)
        config.save(root, cfg)
    return _report(code, cfg, findings, broken + _loosened(root, cfg))
