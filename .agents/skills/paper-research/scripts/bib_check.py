#!/usr/bin/env python3
"""書目核對：把 research/antigravity_raw/D<n>.json 每筆來源，和官方紀錄比對標題、第一作者、年份。

用法寫在 bibcheck/cli.py，各檔案的分工寫在 bibcheck/__init__.py。
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from bibcheck.cli import main  # noqa: E402 - 要先加路徑才找得到
from bibcheck.selftest import _fake_sources, _write_raw, run_case, self_test, self_test_cases  # noqa: E402, F401 - 別的程式和測試從這裡拿

if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
