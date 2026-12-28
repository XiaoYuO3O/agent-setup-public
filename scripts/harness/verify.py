"""檢查專案的門禁有沒有裝齊、裝對。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .launcher import ANTIGRAVITY, CLAUDE, antigravity_handlers
from .plan import (
    FULL_EXTRA_FILES,
    KB_EXTRA_FILES,
    MANDATORY_HARNESS_FILES,
    SCALES,
    TOOL_PACKAGES,
)

# 收尾 Hook 擋過一次之後要放行，不然會一直擋、永遠結束不了
GUARDS = (
    (".claude/hooks/stop_check.py", ("stop_hook_active",), "stop_hook_active 防死鎖保護"),
    (".agents/hooks/stop_check.py", ("continuationActive",), "continuationActive 防死鎖保護"),
    (".agents/hooks/stop_check.py", ('"continue"', "'continue'"), '"continue" 攔截決策'),
)


def _read_json(target_dir: Path, rel: str, defects: list[str]) -> dict[str, Any]:
    path = target_dir / rel
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        defects.append(f"{rel} 語法或讀取失敗：{error}")
        return {}
    if not isinstance(data, dict):
        defects.append(f"{rel} 根節點必須為 JSON 物件。")
        return {}
    return data


def _script_refs(data: dict[str, Any]) -> list[str]:
    commands = [handler.get("command") for handler in antigravity_handlers(data)]
    words = [word for command in commands if isinstance(command, str) for word in command.split()]
    return [word for word in words if word.startswith("hooks/") and word.endswith(".py")]


def verify_project_harness(
    target_dir: Path, scale: str = "lightweight", with_kb: bool = False
) -> list[str]:
    """檢查必裝的檔、JSON 設定、Hook 指到的程式和防卡死保護。

    Args:
        target_dir: 專案資料夾。
        scale: 規模，lightweight 或 full。
        with_kb: 是不是知識庫專案。

    Returns:
        每一項缺漏，沒問題就是空的。

    Raises:
        ValueError: 不認得的規模。
    """
    if scale not in SCALES:
        raise ValueError(f"Unsupported scale: {scale}")
    required = [
        *MANDATORY_HARNESS_FILES,
        *(f"{package}/__init__.py" for package in TOOL_PACKAGES),
        *(FULL_EXTRA_FILES if scale == "full" else ()),
        *(KB_EXTRA_FILES if with_kb else ()),
    ]
    defects = [f"缺少必備檔案：{x}" for x in required if not (target_dir / x).is_file()]
    _read_json(target_dir, CLAUDE, defects)
    for ref in _script_refs(_read_json(target_dir, ANTIGRAVITY, defects)):
        if not (target_dir / ".agents" / ref).is_file():
            defects.append(f"{ANTIGRAVITY} 引用的腳本不存在：.agents/{ref}")
    for rel, words, what in GUARDS:
        path = target_dir / rel
        if path.is_file():
            code = path.read_text(encoding="utf-8", errors="replace")
            if not any(word in code for word in words):
                defects.append(f"{rel} 缺少 {what}。")
    return defects
