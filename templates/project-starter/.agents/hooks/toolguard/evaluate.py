"""把 AntiGravity 和 Claude Code 的格式接到同一套檢查。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

from .commands import _evaluate_command_tool
from .decision import Decision, _ask
from .event import _collect_content_strings, _extract_target_path
from .files import READ_TOOLS, WRITE_TOOLS, _evaluate_file_tool
from .network_files import _evaluate_network_config_write

CLAUDE_COMMAND_TOOLS = frozenset({"bash", "powershell", "mcp__terminal__run_in_terminal"})


CLAUDE_WRITE_TOOLS = frozenset({"write", "edit", "multiedit"})


CLAUDE_READ_TOOLS = frozenset({"read"})


def evaluate_pre_tool(
    event: Dict[str, Any], project_root: Path, network_only: bool = False
) -> Decision:
    """Evaluate an AntiGravity PreToolUse hook payload."""
    tool_call = event.get("toolCall")
    if not isinstance(tool_call, dict):
        return _ask("無效的 toolCall 結構，交由權限策略確認。")

    tool_name = str(tool_call.get("name", "")).strip().lower()
    args = tool_call.get("args")
    if not isinstance(args, dict):
        args = {}

    if tool_name == "run_command":
        return _evaluate_command_tool(args, network_only=network_only)

    if tool_name in WRITE_TOOLS:
        net = _evaluate_network_config_write(
            _extract_target_path(args), "\n".join(_collect_content_strings(args))
        )
        if net is not None:
            return net

    if network_only:
        return _ask("全域網路安全門禁只檢查終端指令與網路設定檔，交由權限策略處理。")

    if tool_name in READ_TOOLS or tool_name in WRITE_TOOLS:
        return _evaluate_file_tool(tool_name, args, project_root)

    return _ask("未納管工具，交由權限策略確認。")


def evaluate_claude_pre_tool(
    event: Dict[str, Any], project_root: Path, network_only: bool = True
) -> Decision:
    """Evaluate a Claude Code PreToolUse payload (tool_name / tool_input)."""
    tool_name = str(event.get("tool_name", "")).strip().lower()
    tool_input = event.get("tool_input")
    if not isinstance(tool_input, dict):
        tool_input = {}

    if tool_name in CLAUDE_COMMAND_TOOLS:
        # Generic git push / deploy confirmations stay with Claude Code's own permission rules.
        return _evaluate_command_tool(tool_input, network_only=network_only, general_gates=False)

    if tool_name in CLAUDE_WRITE_TOOLS:
        raw_path = str(tool_input.get("file_path") or "")
        net = _evaluate_network_config_write(
            raw_path, "\n".join(_collect_content_strings(tool_input))
        )
        if net is not None:
            return net
        if network_only:
            return _ask("全域網路安全門禁只檢查網路設定檔寫入。")
        return _evaluate_file_tool("write_file", {"Path": raw_path}, project_root)

    if tool_name in CLAUDE_READ_TOOLS and not network_only:
        return _evaluate_file_tool(
            "read_file", {"Path": str(tool_input.get("file_path") or "")}, project_root
        )

    return _ask("未納管工具，交由權限策略確認。")


def claude_hook_output(result: Decision) -> str:
    """Map a decision to Claude Code hook JSON; empty string means no decision (normal flow)."""
    decision = result.get("decision")
    if decision == "deny":
        permission = "deny"
    elif decision == "force_ask":
        permission = "ask"
    else:
        return ""
    return json.dumps(
        {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": permission,
                "permissionDecisionReason": result.get("reason", ""),
            }
        }
    )
