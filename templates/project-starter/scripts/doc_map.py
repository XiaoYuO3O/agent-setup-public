#!/usr/bin/env python3
"""文件地圖的入口：檢查 docs/MAP.md，產生 Obsidian 卡片和全貌圖。

用法看 python scripts/doc_map.py --help；各檔案的分工寫在 docmap/__init__.py。
各專案用同一套，差別只在 docs/map.config.json。
"""

import sys

sys.dont_write_bytecode = True  # 不在專案裡留 __pycache__

from docmap.cli import main  # noqa: E402 - 要先關掉 __pycache__ 才能匯入

if __name__ == "__main__":
    raise SystemExit(main())
