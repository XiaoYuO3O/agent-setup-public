"""依序跑全部指令檢查，決定擋、問或放行。"""

from __future__ import annotations

import re
from typing import Any, Callable, Dict, List, Optional, Tuple

from .ask_rules import GENERAL_FORCE_ASK_PATTERNS, NETWORK_FORCE_ASK_PATTERNS
from .decision import Decision, _ask, _deny, _force_ask
from .deny_rules import DENY_CMD_PATTERNS
from .dns import _evaluate_dns
from .event import _extract_command_line
from .firewall import _evaluate_firewall
from .ping import TAILSCALE_PING_RE, _evaluate_ping_command
from .ports import _evaluate_container_publish, _evaluate_portproxy
from .segments import _scrub_data_args, _segments
from .wsl import _evaluate_wsl_in_command

SHELL_META_CHARS = (";", "&", "|", "`", "$(", ">", "<", "\n", "\r")


SAFE_VERIFY_CMD_RE = re.compile(
    r"^(?:"
    r"python3?\s+scripts/workspace_doctor\.py(?:\s|$)"
    r"|python3?\s+scripts/check_[A-Za-z0-9_\-]+\.py(?:\s|$)"
    r"|python3?\s+-m\s+unittest(?:\s|$)"
    r"|pytest(?:\s|$)"
    r")"
)


COMMAND_CHECKS: Tuple[Callable[[str, List[str]], Optional[Decision]], ...] = (
    _evaluate_firewall,
    _evaluate_dns,
    _evaluate_portproxy,
    _evaluate_container_publish,
    _evaluate_wsl_in_command,
)


def _evaluate_command_tool(
    args: Dict[str, Any], network_only: bool = False, general_gates: bool = True
) -> Decision:
    cmd = _extract_command_line(args)
    if not cmd:
        return _ask("空指令或未識別參數，交由權限策略確認。")

    scrubbed = _scrub_data_args(cmd)
    net_cmd = TAILSCALE_PING_RE.sub("tailscale tsping", scrubbed)
    segments = _segments(net_cmd)

    for pat, reason in DENY_CMD_PATTERNS:
        if pat.search(net_cmd):
            return _deny(reason)

    pending: Optional[Decision] = None
    for check in COMMAND_CHECKS:
        res = check(net_cmd, segments)
        if res is None:
            continue
        if res["decision"] == "deny":
            return res
        if pending is None:
            pending = res
    if pending is not None:
        return pending

    patterns = NETWORK_FORCE_ASK_PATTERNS + (GENERAL_FORCE_ASK_PATTERNS if general_gates else ())
    for pat, reason in patterns:
        if pat.search(net_cmd):
            return _force_ask(reason)

    ping_decision = _evaluate_ping_command(net_cmd, segments)
    if ping_decision is not None:
        return ping_decision

    if (
        not network_only
        and ".." not in cmd  # 免得用 scripts/check_/../別的檔.py 混過去
        and not any(meta in cmd for meta in SHELL_META_CHARS)
        and SAFE_VERIFY_CMD_RE.match(cmd)
    ):
        return {"decision": "allow"}

    return _ask("非白名單終端指令，依使用者權限策略確認後執行。")
