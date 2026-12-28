"""上架包自查：檢查 <片>/youtube/ 裡的 metadata.md 與檔案有沒有漏項。2026-11-24 建立（Codex gpt-6.2-astra 審過）。

用法寫在 uploadpack/cli.py，各檔案的分工寫在 uploadpack/__init__.py。
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from uploadpack.cli import main  # noqa: E402 - 要先加路徑才找得到

if __name__ == "__main__":
    raise SystemExit(main())
