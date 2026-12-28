"""Hook 設定裡的 Python 指令：Windows 用 python，macOS 用 python3。"""

from __future__ import annotations

import json
import re
import sys
from collections.abc import Iterator
from typing import Any

PYTHON = re.compile(r"^python3?\s+")
CLAUDE = ".claude/settings.json"
ANTIGRAVITY = ".agents/hooks.json"
NESTED = {"PreToolUse", "PostToolUse"}  # AntiGravity 只有這兩種多包一層 hooks


def default_python_cmd() -> str:
    """這台電腦啟動 Python 的指令。"""
    return "python" if sys.platform == "win32" else "python3"


def _dicts(value: Any) -> list[dict[str, Any]]:
    return [x for x in value if isinstance(x, dict)] if isinstance(value, list) else []


def _claude(data: dict[str, Any]) -> Iterator[dict[str, Any]]:
    hooks = data.get("hooks")
    for groups in hooks.values() if isinstance(hooks, dict) else ():
        for group in _dicts(groups):
            yield from _dicts(group.get("hooks"))


def antigravity_handlers(data: dict[str, Any]) -> Iterator[dict[str, Any]]:
    """列出 AntiGravity 設定裡的每一個 Hook。

    Args:
        data: .agents/hooks.json 的內容。

    Yields:
        每一個 Hook 的設定。
    """
    for group in data.values():
        for event, entries in group.items() if isinstance(group, dict) else ():
            for entry in _dicts(entries):
                if event in NESTED:
                    yield from _dicts(entry.get("hooks"))
                else:
                    yield entry


def adapt_hook_json(rel: str, text: str, python_cmd: str) -> str:
    """把 Hook 設定裡的 Python 指令換掉，其他檔原樣傳回。

    Args:
        rel: 檔案的相對路徑。
        text: 檔案內容。
        python_cmd: 要換成的指令。

    Returns:
        換好的內容。
    """
    if rel not in (CLAUDE, ANTIGRAVITY):
        return text
    data = json.loads(text)
    if not isinstance(data, dict):
        return text
    for handler in _claude(data) if rel == CLAUDE else antigravity_handlers(data):
        command = handler.get("command")
        if isinstance(command, str) and PYTHON.match(command.strip()):
            handler["command"] = PYTHON.sub(f"{python_cmd} ", command.strip(), count=1)
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"
