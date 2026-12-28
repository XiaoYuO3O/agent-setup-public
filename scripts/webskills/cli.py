"""讀指令列。"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .export import export_cloud_skills
from .place import detect_google_drive_web_skills_dir


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(
        description="Export sanitized cloud-ready skill bundles for Gemini Web / Mobile App."
    )
    parser.add_argument(
        "--source",
        type=Path,
        default=Path(__file__).resolve().parents[2] / ".agents" / "skills",
        help="Source .agents/skills directory",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Target output directory (defaults to Google Drive Ai agent/gemini-web-skills)",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Write changes to output directory (default is read-only --dry-run)",
    )
    args = parser.parse_args()

    out_dir = args.output
    if out_dir is None:
        out_dir = detect_google_drive_web_skills_dir()
    if out_dir is None:
        print(
            "[ERROR] 無法自動偵測 Google Drive（Ai agent），請以 --output 指定輸出資料夾。",
            file=sys.stderr,
        )
        return 1

    mode = "APPLY" if args.apply else "DRY-RUN"
    try:
        stats = export_cloud_skills(args.source.resolve(), out_dir, apply=args.apply)
    except Exception as exc:
        print(f"[ERROR] 打包失敗：{exc}", file=sys.stderr)
        return 1

    print(f"=== Gemini Web/App Skill Export ({mode}) ===")
    print(f"來源：{args.source.resolve()}")
    print(f"輸出：{out_dir}")
    print(
        f"共={stats['skills']} 顆｜新增={stats['added']} 更新={stats['updated']} "
        f"移除={stats['removed']} 未變={stats['unchanged']}"
    )
    return 0
