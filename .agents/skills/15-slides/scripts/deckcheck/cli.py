"""指令參數和輸出。"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .check import check_deck_spec


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(
        description="Deterministic rubric checker for 15-slides deck.json"
    )
    parser.add_argument("--spec", required=True, type=Path, help="Path to deck.json")
    parser.add_argument(
        "--max-title-len", type=int, default=45, help="Max non-cover title length (default: 45)"
    )
    parser.add_argument(
        "--edu-mode", action="store_true", help="Enable strict student de-identification check"
    )
    parser.add_argument(
        "--talk-mode",
        action="store_true",
        help="精簡投影片＋講稿模式：檢查每頁字數預算、notes 與 tag（T1–T7）",
    )
    parser.add_argument("--json", action="store_true", help="Output result as JSON")
    args = parser.parse_args()

    defects = check_deck_spec(
        args.spec,
        max_title_len=args.max_title_len,
        edu_mode=args.edu_mode,
        talk_mode=args.talk_mode,
    )
    passed = len(defects) == 0

    if args.json:
        print(
            json.dumps(
                {"spec": str(args.spec), "passed": passed, "defects": defects},
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        if passed:
            print(f"[PASS] {args.spec} 通過 15-slides 全部硬檢核（0 項缺陷）。")
        else:
            print(f"[FAIL] {args.spec} 檢出 {len(defects)} 項缺陷：")
            for i, d in enumerate(defects, start=1):
                print(f"  {i}. {d}")

    return 0 if passed else 1
