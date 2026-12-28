"""讀指令列。"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path
from typing import List, Optional

from .config import DEFAULT_BRANCH, DEFAULT_PUBLIC_REPO, find_missing_required
from .leaks import run_leak_guard
from .publish import get_source_short_sha, publish_snapshot, verify_staged_snapshot
from .tree import copy_clean_tree, sanitize_tree


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Build and publish a sanitized public mirror snapshot (defaults to --dry-run)."
    )
    parser.add_argument(
        "--source",
        default=".",
        help="Path to the private source repository (default: current directory).",
    )
    parser.add_argument(
        "--target-url",
        default=DEFAULT_PUBLIC_REPO,
        help=f"Public mirror Git URL (default: {DEFAULT_PUBLIC_REPO}).",
    )
    parser.add_argument(
        "--branch",
        default=DEFAULT_BRANCH,
        help=f"Target branch on the public mirror (default: {DEFAULT_BRANCH}).",
    )
    parser.add_argument(
        "--author-name",
        default="XiaoYuO3O",
        help="Git commit author name for the public snapshot.",
    )
    parser.add_argument(
        "--author-email",
        default="XiaoYuO3O@users.noreply.github.com",
        help="Git commit author email for the public snapshot.",
    )
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--apply",
        action="store_true",
        help="Actually push to the public mirror after all guards pass (default: dry-run).",
    )
    mode_group.add_argument(
        "--dry-run",
        action="store_true",
        help="Explicit read-only preview (same as the default); cannot be combined with --apply.",
    )
    return parser


def _stop(reason: str, items: List[str]) -> int:
    print(f"\n[阻擋] {reason}，已中止發布：", file=sys.stderr)
    for item in items:
        print(f"  - {item}", file=sys.stderr)
    return 2


def _stage(src_root: Path, staged_dir: Path, target_url: str) -> None:
    """做出要公開的那一份，並印出放了什麼、改了什麼。"""
    staged_dir.mkdir(parents=True, exist_ok=True)
    copied, excluded = copy_clean_tree(src_root, staged_dir)
    modified = sanitize_tree(staged_dir, target_url)
    print(f"Copied : {copied} files")
    print(f"Excluded: {', '.join(excluded) if excluded else '(none)'}")
    print(f"Sanitized ({len(modified)} files):")
    for rel in modified:
        print(f"  - {rel}")


def _guard(staged_dir: Path) -> int:
    """三道關卡；任何一道沒過都不能發佈。"""
    if missing := find_missing_required(staged_dir):
        return _stop("公開快照缺少必帶的檔案", missing)
    if leaks := run_leak_guard(staged_dir):
        return _stop("公開鏡像防外洩掃描發現殘留項目", leaks)
    print("[OK]   防外洩掃描通過（0 筆個人信箱、本機使用者路徑、私有庫或機密殘留）")
    ok, errors = verify_staged_snapshot(staged_dir)
    if not ok:
        return _stop("公開鏡像快照內部檢核未通過", errors)
    print("[OK]   公開鏡像快照通過 check_skills.py 與 unittest 全部檢核")
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    """程式進入點；回傳結束碼。"""
    args = _build_parser().parse_args(argv)
    src_root = Path(args.source).resolve()
    if not (src_root / ".agents" / "skills").is_dir():
        print(f"[阻擋] 找不到 .agents/skills 目錄：{src_root}", file=sys.stderr)
        return 2
    source_sha, place = get_source_short_sha(src_root), f"{args.target_url} [{args.branch}]"
    print(f"=== Public Mirror Snapshot ({'APPLY' if args.apply else 'DRY-RUN'}) ===")
    print(f"Source : {src_root} ({source_sha})")
    print(f"Target : {place}")

    with tempfile.TemporaryDirectory(prefix="public-mirror-stage-") as stage_tmp:
        staged_dir = Path(stage_tmp) / "snapshot"
        _stage(src_root, staged_dir, args.target_url)
        if code := _guard(staged_dir):
            return code
        if not args.apply:
            print("\n[DRY-RUN] 預演全部通過，未推送至遠端。確認無誤後可加上 --apply 正式發布。")
            return 0
        result = publish_snapshot(
            staged_dir=staged_dir,
            public_repo_url=args.target_url,
            branch=args.branch,
            source_sha=source_sha,
            author_name=args.author_name,
            author_email=args.author_email,
        )
    if result["status"] == "unchanged":
        print("\n[OK]   公開鏡像與最新乾淨快照完全一致，無需推送新 commit。")
    else:
        print(f"\n[PASS] 已推送乾淨快照（commit {result['commit']}）至 {place}")
    return 0
