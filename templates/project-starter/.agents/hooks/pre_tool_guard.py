#!/usr/bin/env python3
"""Cross-platform PreToolUse guard for AntiGravity and Claude Code (Python 3.9+, stdlib only).

這裡只負責啟動；規則和各檔案的分工寫在 toolguard/__init__.py，複製時要連那個資料夾一起。
守門程式缺檔或壞掉時，一律交給人確認，不會當作沒事放行。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def _broken(error: Exception) -> int:
    """載入失敗時的回答；這裡不能用到 toolguard 裡的任何東西。"""
    reason = f"門禁程式載入失敗，請人工確認這個動作並修好 toolguard：{type(error).__name__}"
    text = "" if sys.stdin is None or sys.stdin.isatty() else sys.stdin.read()
    if "--claude" in sys.argv or ('"tool_name"' in text and '"toolCall"' not in text):
        answer = {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "ask",
                "permissionDecisionReason": reason,
            }
        }
    else:
        answer = {"decision": "force_ask", "reason": reason}
    print(json.dumps(answer))
    return 0


try:
    from toolguard.cli import main
    from toolguard.evaluate import evaluate_claude_pre_tool, evaluate_pre_tool  # noqa: F401 - 測試用
except Exception as error:  # noqa: BLE001 - 缺檔、語法錯都算，不能放行
    _why = error

    def main() -> int:
        """載入失敗時改用的進入點。"""
        return _broken(_why)


if __name__ == "__main__":
    raise SystemExit(main())
