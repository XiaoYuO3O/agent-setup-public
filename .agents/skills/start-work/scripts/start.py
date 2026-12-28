#!/usr/bin/env python3
"""開工套件的入口。用法：python start.py --help；各檔案的分工寫在 startup/__init__.py。"""

import sys
from pathlib import Path

sys.dont_write_bytecode = True  # 技能資料夾會同步到多處，不留 __pycache__

SHARED = Path(__file__).resolve().parents[2] / "end-work/scripts"  # 共用零件在收工套件裡
NEEDED = ("process.py", "chezmoi.py", "gitrepo.py", "bulkhead.py", "places.py")  # 太舊的收工套件沒有這幾個檔
if missing := [name for name in NEEDED if not (SHARED / "wrapup" / name).is_file()]:
    raise SystemExit(
        f"[停下] 收工套件不在或太舊，缺 {'、'.join(missing)}：{SHARED}\n"
        "start-work 和 end-work 兩個技能要一起同步。"
    )
sys.path.insert(1, str(SHARED))

from startup.cli import main  # noqa: E402 - 要先加路徑才找得到共用零件

if __name__ == "__main__":
    raise SystemExit(main())
