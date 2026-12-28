"""防火牆規則的檢查。"""

from __future__ import annotations

import re
from typing import List, Optional

from .decision import Decision, _deny
from .reasons import DHCP68_REASON, INBOUND_ALLOW_REASON

NEW_FW_RULE_RE = re.compile(r"\bNew-NetFirewallRule\b", re.IGNORECASE)


SET_FW_RULE_RE = re.compile(r"\bSet-NetFirewallRule\b", re.IGNORECASE)


PORT_FILTER_RE = re.compile(r"\bSet-NetFirewallPortFilter\b", re.IGNORECASE)


NETSH_FW_RULE_RE = re.compile(
    r"\bnetsh(?:\.exe)?\s+advfirewall\s+firewall\s+(?:add|set)\s+rule\b", re.IGNORECASE
)


CAMPUSGUARD_WEAKEN_RE = re.compile(
    r"\b(?:Remove-NetFirewallRule|Disable-NetFirewallRule)\b|-Enabled\s+[\"']?(?:False|\$false|0)\b"
    r"|-Action\s+[\"']?Allow\b|\bnetsh(?:\.exe)?\s+advfirewall\s+firewall\s+delete\s+rule\b"
    r"|\benable\s*=\s*no\b",
    re.IGNORECASE,
)


ENABLE_FW_RE = re.compile(
    r"\bEnable-NetFirewallRule\b|\bSet-NetFirewallRule\b[^\n;&|]*-Enabled\s+[\"']?(?:True|\$true|1)\b"
    r"|\bnetsh(?:\.exe)?\s+advfirewall\s+firewall\s+set\s+rule\b[^\n;&|]*\benable\s*=\s*yes\b",
    re.IGNORECASE,
)


EXPOSE_GROUP_RE = re.compile(
    r"Remote\s*Desktop|遠端桌面|File\s+and\s+Printer\s+Sharing|檔案及印表機共用|Network\s+Discovery|網路探索|OpenSSH",
    re.IGNORECASE,
)


LOCALPORT_RE = re.compile(
    r"(?:-LocalPort\s+|\blocalport\s*=\s*)((?:[\"'@(),\s]*\d+(?:\s*-\s*\d+)?)+)", re.IGNORECASE
)


PROFILE_ARG_RE = re.compile(
    r"-Profile\s+([^\n;&|]*?)(?=\s+-[A-Za-z]|$)|\bprofile\s*=\s*([\w,]+)", re.IGNORECASE
)


TAILSCALE_IF_RE = re.compile(r"-InterfaceAlias\s+[\"'(@]*Tailscale\b", re.IGNORECASE)


TAILNET_REMOTE_RE = re.compile(
    r"(?:-RemoteAddress\s+|\bremoteip\s*=\s*)[\"'(@]*100\.64\.0\.0/(?:10|255\.192\.0\.0)\b",
    re.IGNORECASE,
)


def _ports_include(seg: str, port: int) -> bool:
    for m in LOCALPORT_RE.finditer(seg):
        for lo_s, hi_s in re.findall(r"(\d+)(?:\s*-\s*(\d+))?", m.group(1)):
            lo = int(lo_s)
            hi = int(hi_s) if hi_s else lo
            if lo <= port <= hi:
                return True
    return False


def _profile_scope(seg: str) -> Optional[str]:
    """Return 'private' (Private only), 'exposed' (Public/Any/Domain/other) or None (not given)."""
    m = PROFILE_ARG_RE.search(seg)
    if not m:
        return None
    val = (m.group(1) or m.group(2) or "").lower()
    if re.search(r"public|any|domain|all|\d", val):
        return "exposed"
    if "private" in val:
        return "private"
    return "exposed"


def _evaluate_firewall(net_cmd: str, segments: List[str]) -> Optional[Decision]:
    if "campusguard" in net_cmd.lower() and CAMPUSGUARD_WEAKEN_RE.search(net_cmd):
        return _deny(
            "校園網路安全門禁：禁止停用、刪除或改為允許 CampusGuard-* 防火牆規則"
            "（修正請用 templates/campus-network-tailscale-guard.ps1 冪等重套）。"
        )
    if ENABLE_FW_RE.search(net_cmd) and EXPOSE_GROUP_RE.search(net_cmd):
        return _deny(
            "校園網路安全門禁：禁止啟用內建的遠端桌面／檔案及印表機共用／網路探索／OpenSSH 防火牆規則群組"
            "（會對校園網卡開放）；請改建僅綁定 Tailscale 介面的規則。"
        )
    block_ctx = bool(re.search(r"\bBlock\b", net_cmd, re.IGNORECASE))
    for seg in segments:
        if NEW_FW_RULE_RE.search(seg):
            outbound = re.search(r"-Direction\s+[\"']?Out(?:bound)?\b", seg, re.IGNORECASE)
            block = re.search(r"-Action\s+[\"']?Block\b", seg, re.IGNORECASE)
            if block and _ports_include(seg, 68):
                return _deny(DHCP68_REASON)
            if not outbound and not block:
                if TAILSCALE_IF_RE.search(seg) or _profile_scope(seg) == "private":
                    continue
                return _deny(INBOUND_ALLOW_REASON)
        elif SET_FW_RULE_RE.search(seg):
            if _profile_scope(seg) == "exposed" and not block_ctx:
                return _deny(
                    "校園網路安全門禁：禁止把防火牆允許規則套用到 Public／Any／Domain 設定檔；"
                    "開發工具（node / python）入站規則只限 Private（Tailscale）。"
                )
        elif PORT_FILTER_RE.search(seg):
            if block_ctx and _ports_include(seg, 68):
                return _deny(DHCP68_REASON)
        elif NETSH_FW_RULE_RE.search(seg):
            action_m = re.search(r"\baction\s*=\s*(\w+)", seg, re.IGNORECASE)
            action = action_m.group(1).lower() if action_m else ""
            if action == "block" and _ports_include(seg, 68):
                return _deny(DHCP68_REASON)
            dir_m = re.search(r"\bdir\s*=\s*(\w+)", seg, re.IGNORECASE)
            inbound = not dir_m or dir_m.group(1).lower() == "in"
            if action in {"allow", "bypass"} and inbound:
                if _profile_scope(seg) == "private" or TAILNET_REMOTE_RE.search(seg):
                    continue
                return _deny(INBOUND_ALLOW_REASON)
    if re.search(r"\bSet-NetConnectionProfile\b", net_cmd, re.IGNORECASE) and re.search(
        r"-NetworkCategory\s+[\"']?(?:Private|DomainAuthenticated)\b", net_cmd, re.IGNORECASE
    ):
        if not TAILSCALE_IF_RE.search(net_cmd):
            return _deny(
                "校園網路安全門禁：校園實體網卡必須維持 Public；只有 Tailscale 介面可設為 Private。"
            )
    return None
