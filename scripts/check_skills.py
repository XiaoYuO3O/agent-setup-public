#!/usr/bin/env python3
"""Deterministic rubric verifier for antigravity-agent-setup (Python stdlib only).

Checks rubric.md Hard Criteria H2-H6:
  - Default             : H2 (SKILL.md frontmatter, name==folder, non-empty description,
                              <= 500 lines, valid local references/ and scripts/ refs,
                              valid sibling-skill refs like `../11-workspace/scripts/x.py`)
  - --check-sync        : H3 (SHA-256 hash parity across .agents/skills and all 5 global
                              skill sync directories, ignoring synced/.trash/__pycache__)
  - --check-global-rules: H4 (all 5 global rule files identical & each <= 200 lines)
  - --check-readme      : H5 (README.md skill table matches .agents/skills/ bidirectionally)
  - --check-templates   : H6a (all JSON files parse cleanly & all .py files compile cleanly)
  - --check-security    : H6b (zero secret leaks & no tracked .env files)
  - --check-encoding    : H6c (subprocess text=True / open / read_text / write_text must set
                              encoding, guarding Windows cp936/cp950 locales)
  - --all               : run all checks above

Exit code:
  0 = PASS (zero defects)
  1 = FAIL (one or more defects found)
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from skillcheck.cli import main  # noqa: E402 - 要先加路徑才找得到
from skillcheck.encoding import check_encoding, find_encoding_risks  # noqa: E402, F401 - 別的程式和測試從這裡拿
from skillcheck.report_rules import check_global_rules, check_readme_skills  # noqa: E402, F401 - 別的程式和測試從這裡拿
from skillcheck.secrets import check_security  # noqa: E402, F401 - 別的程式和測試從這裡拿
from skillcheck.skill_files import check_skills_dir  # noqa: E402, F401 - 別的程式和測試從這裡拿
from skillcheck.sync import check_sync_parity  # noqa: E402, F401 - 別的程式和測試從這裡拿

if __name__ == "__main__":
    raise SystemExit(main())
