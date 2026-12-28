#!/usr/bin/env python3
"""把新專案骨架和雙平台門禁補進專案，已經有的檔一律不覆蓋。

用法：python scripts/init_project_harness.py --help；各檔案的分工寫在 harness/__init__.py。
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from harness.cli import main  # noqa: E402 - 要先加路徑才找得到
from harness.install import install_project_files  # noqa: E402, F401 - 別的程式從這裡拿
from harness.plan import MANDATORY_HARNESS_FILES, plan_target_files  # noqa: E402, F401 - 同上
from harness.verify import verify_project_harness  # noqa: E402, F401 - 同上

if __name__ == "__main__":
    raise SystemExit(main())
