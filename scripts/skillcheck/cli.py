"""讀指令列，跑全部檢查。"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .encoding import check_encoding
from .report_rules import (
    check_global_rules,
    check_readme_skills,
    check_templates_and_scripts,
    default_global_rule_files,
)
from .secrets import check_security
from .skill_files import check_skills_dir
from .sync import check_sync_parity, default_sync_targets


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(
        description="Deterministic rubric verifier for antigravity-agent-setup"
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parents[2],
        help="Repository root directory",
    )
    parser.add_argument(
        "--check-sync", action="store_true", help="Check SHA-256 parity across 5 global skill dirs"
    )
    parser.add_argument(
        "--check-global-rules",
        action="store_true",
        help="Check 5 global rule files parity & <=200 lines",
    )
    parser.add_argument(
        "--check-readme",
        action="store_true",
        help="Check README.md skill table matches .agents/skills",
    )
    parser.add_argument(
        "--check-templates", action="store_true", help="Check JSON & Python syntax across repo"
    )
    parser.add_argument(
        "--check-security", action="store_true", help="Check for secret patterns and .env files"
    )
    parser.add_argument(
        "--check-encoding",
        action="store_true",
        help="Check text I/O and subprocess calls specify encoding",
    )
    parser.add_argument("--all", action="store_true", help="Run all checks (H2-H6)")
    parser.add_argument("--json", action="store_true", help="Output result as JSON")
    args = parser.parse_args()

    root = args.root.resolve()
    defects: list[str] = []

    # Always run H2
    defects.extend(check_skills_dir(root / ".agents" / "skills"))

    if args.all or args.check_sync:
        defects.extend(check_sync_parity(root / ".agents" / "skills", default_sync_targets()))
    if args.all or args.check_global_rules:
        defects.extend(check_global_rules(default_global_rule_files()))
    if args.all or args.check_readme:
        defects.extend(check_readme_skills(root))
    if args.all or args.check_templates:
        defects.extend(check_templates_and_scripts(root))
    if args.all or args.check_security:
        defects.extend(check_security(root))
    if args.all or args.check_encoding:
        defects.extend(check_encoding(root))

    passed = len(defects) == 0
    if args.json:
        print(
            json.dumps(
                {"root": str(root), "passed": passed, "defects": defects},
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        if passed:
            print(f"[PASS] {root} 通過全部指定檢核（0 項缺陷）。")
        else:
            print(f"[FAIL] {root} 檢出 {len(defects)} 項缺陷：")
            for i, d in enumerate(defects, start=1):
                print(f"  {i}. {d}")

    return 0 if passed else 1
