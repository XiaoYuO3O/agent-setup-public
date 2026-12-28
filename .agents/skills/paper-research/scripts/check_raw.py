#!/usr/bin/env python3
"""調研交件檢核：research/antigravity_raw/D<n>.json 的格式、欄位完整度與配額。

用法寫在 rawcheck/cli.py，各檔案的分工寫在 rawcheck/__init__.py。
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from rawcheck.cli import main  # noqa: E402 - 要先加路徑才找得到
from rawcheck.rules import Config, parse_codes, parse_dims  # noqa: E402, F401 - 別的程式和測試從這裡拿
from rawcheck.selftest import _good_dim, _run_case, self_test, self_test_cases  # noqa: E402, F401 - 別的程式和測試從這裡拿

if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
