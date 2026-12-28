"""指令參數和輸出。"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from .check import verify_file


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Verify citations, source URLs, and schema of paper-research Markdown notes."
    )
    parser.add_argument("files", nargs="+", help="One or more Markdown note paths to verify")
    parser.add_argument(
        "--check-urls",
        action="store_true",
        help="Send HTTP HEAD/GET requests to verify source URLs are reachable (flags 404/DNS errors)",
    )
    parser.add_argument(
        "--strict-kb",
        action="store_true",
        help="Force structured KB checks (Survey/limitations section + page/section evidence in paper cards)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Output machine-readable JSON report for Five-Layer Loop automation",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=10.0,
        help="Per-URL timeout in seconds when --check-urls is enabled (default: 10)",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = _build_parser().parse_args(argv)

    all_defects: List[str] = []
    file_reports: List[Dict[str, Any]] = []
    for raw_path in args.files:
        p = Path(raw_path).expanduser()
        defects, stats = verify_file(
            p,
            check_urls=args.check_urls,
            timeout=args.timeout,
            strict_kb=args.strict_kb,
        )
        file_reports.append({"file": str(p), "stats": stats, "defects": defects})
        if defects:
            all_defects.extend(defects)
        elif not args.as_json:
            extras: List[str] = []
            if stats["cards_checked"]:
                extras.append(f"精要卡片 {stats['cards_checked']} 張皆含證據")
            if args.check_urls:
                extras.append(f"已網路抽驗 {stats['urls_checked']} 條 URL")
            extra_str = f"（{'、'.join(extras)}）" if extras else ""
            print(
                f"[OK] {p.name}: 核實 {stats['refs']} 筆來源、內文引用 {stats['cites']} 個編號，零孤兒引用、零佔位符{extra_str}"
            )

    if args.as_json:
        payload = {
            "status": "FAIL" if all_defects else "PASS",
            "defect_count": len(all_defects),
            "defects": all_defects,
            "files": file_reports,
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 1 if all_defects else 0

    if all_defects:
        print("\n[FAIL] verify_citations 偵測到以下缺陷：", file=sys.stderr)
        for d in all_defects:
            print(f"  - {d}", file=sys.stderr)
        return 1

    print("\n[PASS] verify_citations 全部硬檢核通過")
    return 0
