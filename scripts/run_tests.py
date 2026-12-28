#!/usr/bin/env python3
"""把全部測試平均分成幾份同時跑；一個都不少，只是比較快。

用法：python scripts/run_tests.py [--parts 4] [測試模組…]
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import time
import unittest
from collections.abc import Iterator
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PARTS = 4  # 電腦可能同時在訓練模型，不要全部的核心都用
GENTLE = getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)  # 只有 Windows 有


def _names(suite: unittest.TestSuite) -> Iterator[str]:
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _names(item)
        else:
            yield item.id()


def _find(modules: list[str]) -> list[str]:
    wanted = modules or sorted(f"tests.{path.stem}" for path in (ROOT / "tests").glob("test_*.py"))
    loader = unittest.TestLoader()
    found = [name for module in wanted for name in _names(loader.loadTestsFromName(module))]
    if loader.errors:  # 載入失敗的測試不能當作沒有
        raise SystemExit("有測試載入不了：\n" + "\n".join(loader.errors))
    return found


def _start(names: list[str]) -> subprocess.Popen:
    return subprocess.Popen(
        [sys.executable, "-X", "utf8", "-B", "-m", "unittest", *names],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        encoding="utf-8",
        errors="replace",
        creationflags=GENTLE,
    )


def main(argv: list[str] | None = None) -> int:
    """程式進入點。

    Args:
        argv: 指令參數；None 就用命令列的。

    Returns:
        結束碼，0 是全部通過。
    """
    if hasattr(sys.stdout, "reconfigure"):  # Windows 終端機預設不是 UTF-8，印中文會壞
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parts", type=int, default=PARTS, help="同時跑幾份")
    parser.add_argument("modules", nargs="*", help="例如 tests.test_doc_map，預設全部")
    args = parser.parse_args(argv)
    sys.path.insert(0, str(ROOT))
    begin, names = time.time(), _find(args.modules)
    if not names:
        print("沒有找到任何測試，不能算通過")
        return 1
    runs = [_start(names[part :: args.parts]) for part in range(min(args.parts, len(names)))]
    failed = 0
    for child in runs:
        text = child.communicate()[0]
        if child.returncode:
            failed += 1
            print(text.strip())
    verdict = f"{failed} 份有失敗" if failed else "全部通過"
    print(f"共 {len(names)} 個測試，{time.time() - begin:.0f} 秒，{verdict}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
