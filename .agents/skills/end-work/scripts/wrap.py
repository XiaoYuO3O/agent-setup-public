#!/usr/bin/env python3
"""收工套件的入口。用法：python wrap.py --help；各檔案的分工寫在 wrapup/__init__.py。"""

import sys

sys.dont_write_bytecode = True  # 技能資料夾會同步到多處，不留 __pycache__

from wrapup.cli import main  # noqa: E402 - 要先關掉 __pycache__ 才能匯入

if __name__ == "__main__":
    raise SystemExit(main())
