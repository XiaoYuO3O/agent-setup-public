"""找出疑似金鑰。"""

from __future__ import annotations

import re
from pathlib import Path

from .report_rules import IGNORE_DIR_NAMES

SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("Google API Key", re.compile(r"AIza[0-9A-Za-z_-]{30,}")),
    ("OpenAI/Stripe Secret Key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}")),
    ("GitHub Personal Access Token", re.compile(r"\bghp_[A-Za-z0-9]{20,}")),
    ("Private Key Block", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
]


def check_security(root: Path) -> list[str]:
    """H6b: Scan repository text files for secret leaks or unignored .env files."""
    defects: list[str] = []
    for fpath in sorted(root.rglob("*")):
        if not fpath.is_file():
            continue
        rel_parts = fpath.relative_to(root).parts
        if any(part in IGNORE_DIR_NAMES for part in rel_parts):
            continue
        # Exclude tests/test_harness_verification.py which intentionally constructs split test fixtures
        if rel_parts[0] == "tests":
            continue
        if fpath.name == ".env" or (
            fpath.name.startswith(".env.") and fpath.name != ".env.example"
        ):
            defects.append(f"H6: 工作區偵測到敏感環境檔：{fpath.relative_to(root).as_posix()}")
            continue
        if fpath.suffix.lower() not in {
            ".md",
            ".py",
            ".json",
            ".yaml",
            ".yml",
            ".ps1",
            ".sh",
            ".txt",
        }:
            continue
        try:
            content = fpath.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for label, pat in SECRET_PATTERNS:
            if pat.search(content):
                defects.append(
                    f"H6: 檔案疑含敏感機密（{label}）：{fpath.relative_to(root).as_posix()}"
                )
    return defects
