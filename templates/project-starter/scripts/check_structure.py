#!/usr/bin/env python3
"""程式分工檢查的入口：抓「全部擠在一起」的程式。

用法看 python scripts/check_structure.py --help；各檔案的分工寫在 structure/__init__.py。
檔名用 check_ 開頭，Stop Hook 和收工程式會自己找到它來跑。
"""

import sys

sys.dont_write_bytecode = True  # 不在專案裡留 __pycache__

from structure.cli import main  # noqa: E402 - 要先關掉 __pycache__ 才能匯入

if __name__ == "__main__":
    raise SystemExit(main())
