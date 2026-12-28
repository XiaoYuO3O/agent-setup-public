"""發佈前找有沒有殘留的個人資料或金鑰。"""

from __future__ import annotations

import re
from pathlib import Path
from typing import List, Tuple

from .config import is_text_file

# Patterns that must NEVER remain in the sanitized public snapshot
LEAK_PATTERNS: List[Tuple[str, re.Pattern[str]]] = [
    (
        "GoogleDrive personal account folder",
        re.compile(r"GoogleDrive-(?!\*|<email>|x\b)[A-Za-z0-9._%+-@]+"),
    ),
    (
        "macOS personal home path",
        re.compile(r"/Users/(?!<user>|demo\b|USER\b)[A-Za-z0-9._-]+/"),
    ),
    (
        "Personal email address",
        re.compile(
            r"\b(?!<email>)[A-Za-z0-9._%+-]+@(?!users\.noreply\.github\.com\b|example\.com\b|placeholder\.local\b)[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"
        ),
    ),
    (
        "Private dotfiles repo reference",
        re.compile(r"<your-github>/dotfiles", re.IGNORECASE),
    ),
    (
        "Private Firebase project ID",
        re.compile(r"xiaoyu-ai-apps-[0-9a-z-]+", re.IGNORECASE),
    ),
    (
        "Secret / private key material",
        re.compile(
            r"(-----BEGIN [A-Z ]*PRIVATE KEY-----|AIza[0-9A-Za-z\-_]{30,}|ghp_[0-9A-Za-z]{20,}|gho_[0-9A-Za-z]{20,}|sk-[0-9A-Za-z]{20,}|xoxb-[0-9A-Za-z-]{20,})"
        ),
    ),
]


def run_leak_guard(dst_root: Path) -> List[str]:
    """Scan every file in the staged snapshot for forbidden PII or secrets."""
    findings: List[str] = []

    if (dst_root / "handoff.md").exists():
        findings.append("handoff.md: 根目錄私人交接檔不得出現在公開鏡像中")
    if (dst_root / "specs").exists():
        findings.append("specs/: 內部需求規格卡（可能含真實人名）不得出現在公開鏡像中")

    for path in sorted(dst_root.rglob("*")):
        if not path.is_file() or not is_text_file(path):
            continue
        rel_posix = path.relative_to(dst_root).as_posix()
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for lineno, line in enumerate(text.splitlines(), start=1):
            for label, pattern in LEAK_PATTERNS:
                if pattern.search(line):
                    findings.append(f"{rel_posix}:{lineno}: [{label}] {line.strip()[:120]}")
    return findings
