"""看文字：標記有沒有成對、機密、佔位字。"""

from __future__ import annotations

import re
from typing import Any

TAG_NAMES = ("PASS", "FAIL", "WARN")


MARKUP_STRIP_RE = re.compile(r"\*\*|==|\[/?(?:PASS|FAIL|WARN)\]")


SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("Google API Key", re.compile(r"AIza[0-9A-Za-z_-]{30,}")),
    ("OpenAI/Stripe Secret Key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}")),
    ("GitHub Personal Access Token", re.compile(r"\bghp_[A-Za-z0-9]{20,}")),
    ("Private Key Block", re.compile(r"BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY")),
]


PLACEHOLDER_RE = re.compile(
    r"(?:\bLorem ipsum\b|\bTBD\b|\bTODO\b|範例佔位文字|範例文字)", re.IGNORECASE
)


EDU_PII_RE = re.compile(
    r"(?:\bstudent_name\b|\bstudentName\b|\breal_name\b|\brealName\b|"
    r"請輸入(?:學生)?真實姓名|收集(?:學生)?真實姓名|學生姓名\s*[:：]|真實姓名\s*[:：])",
    re.IGNORECASE,
)


def _iter_strings(obj: Any, path: str = "") -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    if isinstance(obj, str):
        found.append((path, obj))
    elif isinstance(obj, list):
        for i, item in enumerate(obj):
            found.extend(_iter_strings(item, f"{path}[{i}]"))
    elif isinstance(obj, dict):
        for k, v in obj.items():
            sub = f"{path}.{k}" if path else str(k)
            found.extend(_iter_strings(v, sub))
    return found


def _check_balanced_tags(text: str) -> list[str]:
    issues: list[str] = []
    for tag in TAG_NAMES:
        opens = len(re.findall(rf"\[{tag}\]", text))
        closes = len(re.findall(rf"\[/{tag}\]", text))
        if opens != closes:
            issues.append(f"[{tag}] 標籤未成對閉合（開 {opens} / 關 {closes}）")
    return issues


def _strip_markup(text: str) -> str:
    return MARKUP_STRIP_RE.sub("", text).replace("\n", " ").strip()
