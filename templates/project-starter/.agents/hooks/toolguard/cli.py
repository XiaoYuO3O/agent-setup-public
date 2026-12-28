"""指令參數和輸出；檢查本身出錯時交給人確認，不放行。"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .decision import _force_ask
from .evaluate import claude_hook_output, evaluate_claude_pre_tool, evaluate_pre_tool
from .event import _read_stdin_event


def main() -> int:
    parser = argparse.ArgumentParser(description="AntiGravity / Claude Code PreToolUse guard")
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parents[3],
        help="Project root directory (default: two levels above .agents/hooks/)",
    )
    parser.add_argument(
        "--network-only",
        action="store_true",
        help="Only enforce command/network safety gates (machine-global hooks)",
    )
    parser.add_argument(
        "--claude",
        action="store_true",
        help="Claude Code hook mode (auto-detected from a tool_name payload)",
    )
    args = parser.parse_args()

    event = _read_stdin_event()
    claude_mode = args.claude or ("tool_name" in event and "toolCall" not in event)

    if claude_mode:
        try:
            root = Path(str(event.get("cwd") or args.root))
            result = evaluate_claude_pre_tool(event, root.resolve(), network_only=args.network_only)
        except Exception as exc:  # 檢查沒跑成就不能當作通過，交給人確認
            result = _force_ask(f"門禁腳本例外，請人工確認：{type(exc).__name__}")
        out = claude_hook_output(result)
        if out:
            print(out)
        return 0

    try:
        result = evaluate_pre_tool(event, args.root.resolve(), network_only=args.network_only)
    except Exception as exc:
        result = _force_ask(f"門禁腳本例外，請人工確認：{type(exc).__name__}")
    print(json.dumps(result))
    return 0
