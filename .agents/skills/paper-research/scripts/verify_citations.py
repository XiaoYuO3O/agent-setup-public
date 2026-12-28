#!/usr/bin/env python3
"""Deterministic citation and note-schema verifier for paper-research (Python 3.9+ stdlib only).

Checks generated Markdown literature notes (Obsidian Clipping/ and 知識庫/ notes) for:
  1. Required YAML frontmatter keys: project, updated, source_count (positive integer).
  2. Reference entries ([1]..[N]) each contain a verifiable source (http(s)://, doi:, or arXiv:)
     and no fake/placeholder domains (example.com, placeholder, localhost).
  3. Zero orphan in-text citations: every [k] cited in body text exists in the reference list.
  4. Zero ghost placeholders (TBD, TODO, 待補, URL待查, INSERT_URL, etc.) while allowing
     honest missing-data markers like 「原文未載」.
  5. Structured KB checks (auto-enabled when frontmatter tags include 'literature-review',
     or forced via --strict-kb):
       - Must include a Survey / limitations / counter-example section.
       - Every paper card heading (### [k] ...) must include page/section evidence
         (e.g., p.12, Section 3, Table 1, 第3頁) or explicitly state 「原文未載」.
  6. Optional (--check-urls): HTTP HEAD/GET reachability probe to flag 404/410/DNS dead links.
  7. Optional (--json): Machine-readable JSON report for Five-Layer Loop automation.

Exit codes:
  0 = PASS (zero defects)
  1 = FAIL (one or more defects found)
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from citecheck.check import verify_file  # noqa: E402, F401 - 別的程式和測試從這裡拿
from citecheck.cli import main  # noqa: E402 - 要先加路徑才找得到

if __name__ == "__main__":
    raise SystemExit(main())
