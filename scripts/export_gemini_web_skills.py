#!/usr/bin/env python3
"""Export & sanitize cloud-compatible skills for Gemini Web / Mobile App upload.

Reads the single source of truth `<repo>/.agents/skills/` (30 skills), selects the
10 skills suitable for Gemini Web / Mobile App (without local shell/Git/MCP access),
renames them to lowercase hyphenated identifiers, strips local-only `scripts/` and
hidden/binary files, injects a brief Gemini cloud adaptation note, verifies zero
secret leaks, and writes clean upload-ready folders into Google Drive
`Ai agent/gemini-web-skills/` (or a custom `--output` directory).

Defaults to `--dry-run` (read-only preview). Pass `--apply` to write changes.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from webskills.catalog import (
    MAX_GEMINI_DESC_UTF8_BYTES,  # noqa: E402, F401 - 別的程式和測試從這裡拿
    SELECTED_CLOUD_SKILLS,  # noqa: E402, F401 - 測試從這裡拿
)
from webskills.cli import main  # noqa: E402 - 要先加路徑才找得到
from webskills.convert import (  # noqa: E402, F401 - 別的程式和測試從這裡拿
    ALLOWED_TEXT_EXTS,  # noqa: E402, F401 - 同上
    _rewrite_skill_md,
    _scan_for_secrets,
)
from webskills.export import export_cloud_skills  # noqa: E402, F401 - 別的程式和測試從這裡拿

if __name__ == "__main__":
    raise SystemExit(main())
