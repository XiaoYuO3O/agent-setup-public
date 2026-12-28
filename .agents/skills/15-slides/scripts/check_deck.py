#!/usr/bin/env python3
"""Deterministic rubric checker for 15-slides deck.json specs (Python stdlib only).

Checks slides-rubric.md Hard Criteria H1-H7 so completion is decided by code
rather than self-claim.

Usage:
    python check_deck.py --spec output/deck.json
    python check_deck.py --spec output/deck.json --json
    python check_deck.py --spec output/deck.json --edu-mode
    python check_deck.py --spec output/deck.json --talk-mode   # 精簡投影片＋講稿

Exit code:
    0 = PASS (zero defects)
    1 = FAIL (one or more defects found)
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from deckcheck.check import check_deck_spec  # noqa: E402, F401 - 別的程式和測試從這裡拿
from deckcheck.cli import main  # noqa: E402 - 要先加路徑才找得到

if __name__ == "__main__":
    raise SystemExit(main())
