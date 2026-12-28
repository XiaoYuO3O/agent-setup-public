#!/usr/bin/env python3
"""Build and publish a sanitized, history-free public mirror snapshot (Python stdlib only).

Why not `git push --mirror`?
Private repos often contain personal emails, local user paths, or private notes in older
git history. This script builds a clean snapshot from the current working tree, excludes
private files (such as root `handoff.md`), strips personal paths/emails via regex, runs a
strict leak guard + `check_skills.py` + `unittest` against the staged snapshot, and only
pushes to the public mirror when `--apply` is explicitly passed and all guards exit 0.

Defaults to `--dry-run` (read-only preview + full leak verification).
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from mirror.cli import main  # noqa: E402 - 要先加路徑才找得到
from mirror.config import REQUIRED_REL_PATHS, find_missing_required  # noqa: E402, F401 - 測試從這裡拿
from mirror.tree import copy_clean_tree  # noqa: E402, F401 - 同上

if __name__ == "__main__":
    raise SystemExit(main())
