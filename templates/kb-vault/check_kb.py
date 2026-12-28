#!/usr/bin/env python3
"""Deterministic rubric checker for One-Desk Three-Cabinets knowledge vaults.

Checks K1-K5 in templates/kb-vault/rubric.md without modifying any files (read-only).

Usage:
    python check_kb.py --root /path/to/sensebar-ai-agent-vault
    python check_kb.py --root /path/to/vault --json

Exit code:
    0 = PASS (zero defects)
    1 = FAIL (one or more defects found)
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

WIKILINK_RE = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]+)?(?:\|[^\]]+)?\]\]")
SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("Google API Key", re.compile(r"AIza[0-9A-Za-z_-]{30,}")),
    ("OpenAI/Stripe Secret Key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}")),
    ("GitHub Token", re.compile(r"\bghp_[A-Za-z0-9]{20,}")),
    ("Private Key Block", re.compile(r"BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY")),
]


def _resolve_wikilink(root: Path, target: str) -> bool:
    cleaned = target.strip().replace("\\", "/")
    candidates = [
        root / cleaned,
        root / f"{cleaned}.md",
    ]
    return any(c.is_file() for c in candidates)


ENV_FILE = re.compile(r"(^|/)\.env($|\.(?!example$).*)", re.IGNORECASE)


def _git(vault: Path, *args: str) -> tuple[str, str]:
    """回傳（git 印出的內容, 沒辦法執行的原因）。"""
    try:
        proc = subprocess.run(["git", "-C", str(vault), *args], capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return "", str(exc)
    return ("" if proc.returncode else proc.stdout.decode("utf-8", errors="replace")), ""


def _check_readonly_folders(vault: Path) -> list[str]:
    """K1: Read-only directories exist & no tracked modifications/deletions in git."""
    defects: list[str] = []
    if not (vault / "Clipping").is_dir():
        defects.append("K1: 缺少原始素材櫃資料夾 Clipping/。")
    if not (vault / "創作庫").is_dir():
        defects.append("K1: 缺少個人創作櫃資料夾 創作庫/。")
    if not (vault / ".git").exists():
        return defects
    out, failed = _git(vault, "status", "--porcelain", "-z", "--", "Clipping", "創作庫")
    if failed:
        defects.append(f"K1: 無法執行 git status 檢查唯讀目錄：{failed}")
    for entry in filter(None, out.split("\x00")):
        xy = entry[:2]
        rel_path = entry[3:] if len(entry) > 3 else entry
        # Untracked new files ('??') are allowed during incremental fetch; M/D/R are forbidden!
        if any(flag in xy for flag in ("M", "D", "R")):
            defects.append(f"K1: 唯讀目錄檔案遭修改或刪除（git status='{xy}'）：{rel_path}")
    return defects


def _check_links(vault: Path, kb_dir: Path) -> list[str]:
    """K3: links in Index.md must resolve. K4: no orphan notes inside 知識庫/."""
    defects: list[str] = []
    linked: set[str] = set()
    for match in WIKILINK_RE.finditer((kb_dir / "Index.md").read_text(encoding="utf-8")):
        raw_target = match.group(1).strip()
        linked.add(raw_target.replace("\\", "/").removesuffix(".md"))
        if not _resolve_wikilink(vault, raw_target):
            defects.append(f"K3: 知識庫/Index.md 存在斷鏈：[[{raw_target}]]")
    for md_file in sorted(kb_dir.rglob("*.md")):
        rel = md_file.relative_to(vault).as_posix()
        if md_file.name not in ("Index.md", "Log.md") and rel.removesuffix(".md") not in linked:
            defects.append(f"K4: 知識庫筆記未掛載於 Index.md（孤兒檔案）：{rel}")
    return defects


def _check_secrets(vault: Path, kb_dir: Path) -> list[str]:
    """K5: Secret scan inside 知識庫/ and root markdowns + Git-tracked .env check."""
    defects: list[str] = []
    if (vault / ".git").exists():
        out, failed = _git(vault, "ls-files")
        if failed:
            defects.append(f"K5: 無法執行 git ls-files 檢查 .env 追蹤狀態：{failed}")
        for tracked in out.splitlines():
            name = tracked.strip().replace("\\", "/")
            if name and ENV_FILE.search(name):
                defects.append(f"K5: 敏感環境檔遭 Git 追蹤：{name}")
    for path in [*kb_dir.rglob("*.md"), *(p for p in vault.glob("*.md") if p.is_file())]:
        rel = path.relative_to(vault).as_posix()
        try:
            content = path.read_text(encoding="utf-8", errors="ignore")
        except OSError as exc:
            defects.append(f"K5: 檔案讀不到，沒辦法確認有沒有機密：{rel}（{exc}）")
            continue
        for label, pattern in SECRET_PATTERNS:
            if pattern.search(content):
                defects.append(f"K5: 檔案疑含敏感機密（{label}）：{rel}")
    return defects


def _is_blank(path: Path) -> bool:
    return not path.is_file() or not path.read_text(encoding="utf-8").strip()


def check_kb_vault(root: Path) -> list[str]:
    """Return human-readable defect list for a Three-Layer KB vault. Empty = PASS."""
    vault = root.resolve()
    kb_dir = vault / "知識庫"
    defects = _check_readonly_folders(vault)
    # K2: Index.md & Log.md；沒有索引，後面的就沒得查
    if not kb_dir.is_dir():
        return [*defects, "K2: 缺少結構化知識庫資料夾 知識庫/。"]
    if _is_blank(kb_dir / "Index.md"):
        return [*defects, "K2: 缺少或空白之 知識庫/Index.md。"]
    if _is_blank(kb_dir / "Log.md"):
        defects.append("K2: 缺少或空白之 知識庫/Log.md。")
    return [*defects, *_check_links(vault, kb_dir), *_check_secrets(vault, kb_dir)]


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(
        description="Read-only deterministic checker for Three-Layer KB vaults"
    )
    parser.add_argument("--root", required=True, type=Path, help="Path to KB vault repository root")
    parser.add_argument("--json", action="store_true", help="Output result as JSON")
    args = parser.parse_args()

    defects = check_kb_vault(args.root)
    passed = len(defects) == 0

    if args.json:
        print(
            json.dumps(
                {"root": str(args.root), "passed": passed, "defects": defects},
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        if passed:
            print(f"[PASS] {args.root} 通過三層知識庫全部硬檢核（0 項缺陷）。")
        else:
            print(f"[FAIL] {args.root} 檢出 {len(defects)} 項缺陷：")
            for i, d in enumerate(defects, start=1):
                print(f"  {i}. {d}")

    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
