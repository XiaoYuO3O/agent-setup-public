"""讀 Hook 傳進來的內容，找出路徑、指令和新內容。"""

from __future__ import annotations

import json
import re
import sys
from typing import Any, Dict, List

PATH_ARG_KEYS = frozenset({"Path", "TargetFile", "AbsolutePath", "path", "file_path"})


NON_CONTENT_KEY_RE = re.compile(
    r"old|target|search|find|original|instruction|description|explanation|summary",
    re.IGNORECASE,
)


def _read_stdin_event() -> Dict[str, Any]:
    """Read optional JSON payload from stdin without failing on empty or non-JSON input."""
    if sys.stdin is None or sys.stdin.isatty():
        return {}
    if hasattr(sys.stdin, "reconfigure"):
        try:
            sys.stdin.reconfigure(encoding="utf-8", errors="replace")
        except (OSError, ValueError):
            pass
    try:
        raw = sys.stdin.read().strip()
    except OSError:
        return {}
    if not raw:
        return {}
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        return {}


def _extract_target_path(args: Dict[str, Any]) -> str:
    for key in ("Path", "TargetFile", "AbsolutePath", "path", "file_path"):
        val = args.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return ""


def _extract_command_line(args: Dict[str, Any]) -> str:
    for key in ("CommandLine", "command_line", "command"):
        val = args.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return ""


def _collect_content_strings(obj: Any, key: str = "") -> List[str]:
    """Collect new-content strings from tool args (skips paths, old/target text and descriptions)."""
    if key and (key in PATH_ARG_KEYS or NON_CONTENT_KEY_RE.search(key)):
        return []
    if isinstance(obj, str):
        return [obj]
    if isinstance(obj, dict):
        out: List[str] = []
        for k, v in obj.items():
            out.extend(_collect_content_strings(v, str(k)))
        return out
    if isinstance(obj, list):
        out = []
        for item in obj:
            out.extend(_collect_content_strings(item, key))
        return out
    return []
