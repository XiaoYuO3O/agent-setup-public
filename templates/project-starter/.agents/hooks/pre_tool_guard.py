#!/usr/bin/env python3
"""Cross-platform PreToolUse guard for AntiGravity and Claude Code (Python 3.9+, stdlib only).

Evaluation order: deny -> force_ask -> allow -> ask.

File tools
- Hard-denies reading/writing .env (except .env.example), *.pem, *.key,
  *firebase-adminsdk*.json and *service*account*.json; hard-denies writing into
  read-only asset folders (Clipping/, 創作庫/).
- Checks writes to network config files (.wslconfig, wsl.conf, resolv.conf):
  WSL mirrored/bridged/firewall=false/vmSwitch and external nameservers are denied.

Commands (campus network policy, see templates/campus-network-tailscale-guard.md)
- deny: git push --force, rm -rf /, Tailscale exit node (advertise or use), subnet
  routes and funnel; turning the firewall off or default-allow inbound; inbound allow
  rules not bound to Tailscale (or Private); enabling the Remote Desktop / file
  sharing / network discovery / OpenSSH rule groups; disabling CampusGuard-* rules;
  blocking the DHCP client port UDP 68; ICS sharing and IP forwarding; starting or
  auto-starting SharedAccess / DHCP / DNS services; DNS / DHCP server installs and
  daemons; external DNS servers; WSL mirrored/bridged networking, relaxing the
  Hyper-V firewall, portproxy on 0.0.0.0; container ports 22/53/67/68/3389 on all
  interfaces; MAC spoofing; scanners; P2P (BitTorrent) clients; flood, infinite and
  sweep ping.
- force_ask: SSH, firewall / NIC / DNS / route / static IP changes, SharedAccess
  changes, NAT and forwarding, remote-lockout actions (tailscale down, ipconfig
  /release), wsl --unregister, P2P sync tools and non-Tailnet ping targets; plus
  git push / reset --hard / gh repo create / firebase deploy (AntiGravity only).
- Data-only arguments (git commit messages, grep / rg / findstr / Select-String
  patterns, file names given to cat / ls) are ignored when matching, unless the
  segment uses command substitution or redirection, or the command pipes into an
  interpreter.

Modes
- default: AntiGravity project hook; prints {"decision", "reason"} JSON.
- --network-only: machine-global hooks; only command/network gates and network
  config file writes are enforced, everything else returns "ask" (defer).
- --claude (auto-detected from Claude Code's tool_name payload): prints
  hookSpecificOutput with permissionDecision "deny" or "ask" and prints nothing
  otherwise, so Claude Code's normal permission flow applies. Never auto-approves
  and fails open on internal errors.

Hook commands
- AntiGravity (.agents/hooks.json): Windows `python hooks/pre_tool_guard.py`,
  macOS `python3 hooks/pre_tool_guard.py`.
- Claude Code (~/.claude/settings.json; sh on macOS, Git Bash on Windows):
  PY=python3; [ "$OS" = Windows_NT ] && PY=python; "$PY" "$HOME/.claude/hooks/pre_tool_guard.py" --network-only --claude
- Campus DNS allow-list: env CAMPUS_DNS_SERVERS (comma separated);
  default 120.117.2.1,120.117.2.2 (STUST).
"""

from __future__ import annotations

import argparse
import ipaddress
import json
import os
import re
import shlex
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

Decision = Dict[str, str]

READ_TOOLS = frozenset({"read_file", "view_file"})
WRITE_TOOLS = frozenset(
    {"edit_file", "write_file", "replace_file_content", "multi_replace_file_content", "write_to_file"}
)
CLAUDE_COMMAND_TOOLS = frozenset({"bash", "powershell", "mcp__terminal__run_in_terminal"})
CLAUDE_WRITE_TOOLS = frozenset({"write", "edit", "multiedit"})
CLAUDE_READ_TOOLS = frozenset({"read"})
READONLY_DIR_NAMES = frozenset({"clipping", "創作庫"})
PATH_ARG_KEYS = frozenset({"Path", "TargetFile", "AbsolutePath", "path", "file_path"})
NON_CONTENT_KEY_RE = re.compile(
    r"old|target|search|find|original|instruction|description|explanation|summary",
    re.IGNORECASE,
)
NETWORK_CONFIG_FILENAMES = frozenset({".wslconfig", "wsl.conf", "resolv.conf"})

SERVICE_ACCOUNT_RE = re.compile(r"service[-_]?account.*\.json$", re.IGNORECASE)

# STUST campus DNS (DHCP-assigned); override with CAMPUS_DNS_SERVERS for other campuses.
CAMPUS_DNS_DEFAULT = ("120.117.2.1", "120.117.2.2")
# Tailscale MagicDNS, loopback stubs and the WSL dnsTunneling resolver are always fine.
ALWAYS_ALLOWED_DNS = (
    "100.100.100.100",
    "127.0.0.1",
    "127.0.0.53",
    "10.255.255.254",
    "::1",
    "fd7a:115c:a1e0::53",
)

_I = re.IGNORECASE

DHCP68_REASON = (
    "校園網路安全門禁：禁止封鎖 UDP 68（DHCP 用戶端埠）；校園網卡以 DHCP 取得 IP，"
    "擋 68 會續約失敗整台斷線（Tailscale 也一起斷），只可擋 UDP 67。"
)
INBOUND_ALLOW_REASON = (
    "校園網路安全門禁：入站允許規則必須綁定 -InterfaceAlias Tailscale 且 -RemoteAddress 100.64.0.0/10"
    "（開發工具可僅限 -Profile Private），禁止對校園網卡（Public）開放。"
)
SERVICE_START_REASON = (
    "校園網路安全門禁：禁止手動啟動 ICS（SharedAccess）／DHCP／DNS 服務；"
    "SharedAccess 只保持「手動」，由 WSL／Hyper-V 按需觸發。"
)
SCAN_REASON = (
    "校園網路安全門禁：禁止網路掃描／攻擊工具（nmap / masscan / hping / arp-scan / nc -z 等）；"
    "南臺要點第四點：掃描網路埠或位址即視為中毒電腦，立即停權。"
)
P2P_REASON = (
    "校園網路安全門禁：南臺一律禁止 P2P 類型軟體（BitTorrent 等）；"
    "教學研究需先填 P2P 軟體使用申請表。"
)

DENY_CMD_PATTERNS: Tuple[Tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(r"\bgit\s+push\b[^\n;&|]*(?:\s--force\b|\s-f\b|\s\+[^\s+])", _I),
        "禁止執行強制推送（git push --force / -f / +refspec）。",
    ),
    (
        re.compile(r"\brm\s+-[a-zA-Z]*(?:r[a-zA-Z]*f|f[a-zA-Z]*r)[a-zA-Z]*\s+/(?:\s|$|\*)", _I),
        "禁止執行根目錄遞迴刪除指令（rm -rf /）。",
    ),
    # --- Tailscale: never a gateway, never routed through another gateway ---
    (
        re.compile(
            r"\btailscale(?:\.exe)?\s+(?:up|set)\b[^\n;&|]*--advertise-exit-node(?!\s*=\s*false\b)", _I
        ),
        "校園網路安全門禁：禁止將校園電腦設為 Tailscale Exit Node（避免異常跳板流量被關 IP）。",
    ),
    (
        re.compile(
            r"\btailscale(?:\.exe)?\s+(?:up|set)\b[^\n;&|]*--advertise-routes"
            r"(?:=(?!$|\"\"|''|\s)|\s+(?!-|\s|$|\"\"|''))\S+",
            _I,
        ),
        "校園網路安全門禁：禁止宣告 Tailscale Subnet Router（--advertise-routes），避免暴露校內網段。",
    ),
    (
        re.compile(
            r"\btailscale(?:\.exe)?\s+(?:up|set)\b[^\n;&|]*--exit-node"
            r"(?:=(?!$|\"\"|''|\s)|\s+(?!-|\s|$|\"\"|''))\S+",
            _I,
        ),
        "校園網路安全門禁：校園電腦不得使用他台 Exit Node（全部流量改走外部節點會繞過校園管制）；"
        "清除請用 --exit-node=。",
    ),
    (
        re.compile(r"\btailscale(?:\.exe)?\s+funnel\b", _I),
        "校園網路安全門禁：禁止透過 tailscale funnel 對公網暴露本機服務。",
    ),
    # --- Firewall must stay on with default-block inbound ---
    (
        re.compile(r"\bnetsh(?:\.exe)?\s+advfirewall\s+set\b[^\n;&|]*\bstate\s+off\b", _I),
        "校園網路安全門禁：禁止關閉 Windows 防火牆（避免 DNS/DHCP/SSH 暴露遭攻擊或被關 IP）。",
    ),
    (
        re.compile(r"\bnetsh(?:\.exe)?\s+advfirewall\s+set\b[^\n;&|]*\bfirewallpolicy\s+allowinbound\b", _I),
        "校園網路安全門禁：禁止將防火牆預設入站改為允許。",
    ),
    (
        re.compile(r"\bnetsh(?:\.exe)?\s+firewall\s+set\s+opmode\b[^\n;&|]*\bdisable\b", _I),
        "校園網路安全門禁：禁止關閉 Windows 防火牆。",
    ),
    (
        re.compile(r"\bSet-NetFirewallProfile\b[^\n;&|]*-Enabled\s+[\"']?(?:False|\$false|0)\b", _I),
        "校園網路安全門禁：禁止停用 Windows 防火牆設定檔。",
    ),
    (
        re.compile(r"\bSet-NetFirewallProfile\b[^\n;&|]*-DefaultInboundAction\s+[\"']?Allow\b", _I),
        "校園網路安全門禁：禁止將防火牆預設入站改為允許。",
    ),
    (
        re.compile(
            r"\b(?:Stop-Service|sc(?:\.exe)?\s+stop|net(?:\.exe)?\s+stop)\b[^\n;&|]*\bmpssvc\b"
            r"|\bSet-Service\b(?=[^\n;&|]*\bmpssvc\b)[^\n;&|]*-StartupType\s+[\"']?(?:Disabled|Manual)\b"
            r"|\bsc(?:\.exe)?\s+config\s+mpssvc\b[^\n;&|]*\bstart=\s*(?:disabled|demand)\b",
            _I,
        ),
        "校園網路安全門禁：禁止停止或停用 Windows 防火牆服務（MpsSvc）。",
    ),
    (
        re.compile(
            r"\bufw\s+disable\b|\bsystemctl\s+(?:stop|disable|mask)\s+(?:ufw|firewalld|nftables)\b"
            r"|\biptables\s+-P\s+INPUT\s+ACCEPT\b|\bsocketfilterfw\b[^\n;&|]*--setglobalstate\s+off\b"
            r"|\bpfctl\s+-d\b",
            _I,
        ),
        "校園網路安全門禁：禁止關閉 Linux／macOS 防火牆。",
    ),
    (
        re.compile(
            r"\bSet-NetFirewallHyperV(?:VMSetting|Profile)\b[^\n;&|]*"
            r"(?:-DefaultInboundAction\s+[\"']?Allow\b|-Enabled\s+[\"']?(?:False|\$false|0)\b)",
            _I,
        ),
        "WSL 門禁：禁止放寬或停用 WSL／Hyper-V 防火牆（預設入站必須維持 Block）。",
    ),
    # --- No ICS / routing on the campus NIC (= rogue DHCP / NAT gateway) ---
    (
        re.compile(r"\.EnableSharing\s*\(", _I),
        "校園網路安全門禁：禁止在網卡啟用 ICS 網際網路連線共用（會對校園網段發 DHCP／當 NAT 分享器）。",
    ),
    (
        re.compile(
            r"\bSet-NetIPInterface\b[^\n;&|]*-Forwarding\s+[\"']?(?:Enabled|1|\$true)\b"
            r"|\bnetsh(?:\.exe)?\s+(?:interface|int)\s+(?:ip|ipv4|ipv6)\s+set\s+(?:interface|int)\b"
            r"[^\n;&|]*\bforwarding\s*=\s*enabled?\b"
            r"|\b(?:Set-ItemProperty|New-ItemProperty|reg(?:\.exe)?\s+add)\b[^\n;&|]*\bIPEnableRouter\b",
            _I,
        ),
        "校園網路安全門禁：禁止開啟 Windows IP 轉送（路由器／分享器行為）。",
    ),
    # --- SharedAccess / DHCP / DNS services ---
    (
        re.compile(
            r"\b(?:Start-Service|Restart-Service)\b[^\n;&|]*"
            r"(?:\bSharedAccess\b|\bDHCPServer\b|(?<![\w-])DNS(?![\w-]|\s+Client))",
            _I,
        ),
        SERVICE_START_REASON,
    ),
    (
        re.compile(
            r"\b(?:sc|net)(?:\.exe)?\s+start\s+[\"']?(?:SharedAccess|DHCPServer|DNS(?!\s+Client))\b", _I
        ),
        SERVICE_START_REASON,
    ),
    (
        re.compile(r"\bSet-Service\b(?=[^\n;&|]*\bSharedAccess\b)[^\n;&|]*-StartupType\s+[\"']?Automatic", _I),
        "校園網路安全門禁：SharedAccess 只可設「手動」，禁止設為自動啟動。",
    ),
    (
        re.compile(
            r"\bSet-Service\b(?=[^\n;&|]*\b(?:DHCPServer|DNS(?!\s+Client))\b)"
            r"[^\n;&|]*-StartupType\s+[\"']?(?:Automatic|Manual)",
            _I,
        ),
        "校園網路安全門禁：禁止將 DHCP／DNS 伺服器服務設為自動或手動啟動。",
    ),
    (
        re.compile(
            r"\bsc(?:\.exe)?\s+config\s+(?:SharedAccess\b[^\n;&|]*\bstart=\s*(?:auto|delayed-auto)"
            r"|(?:DHCPServer|DNS)\b[^\n;&|]*\bstart=\s*(?:auto|delayed-auto|demand))\b",
            _I,
        ),
        "校園網路安全門禁：禁止將 SharedAccess 設為自動，或將 DHCP／DNS 伺服器服務設為可啟動。",
    ),
    # --- DNS / DHCP servers (Windows, Linux, WSL, macOS) ---
    (
        re.compile(
            r"(?:^\s*|[;&|(\n]\s*|\bsudo\s+(?:-\S+\s+)*)"
            r"(?:dnsmasq|dhcpd|udhcpd|isc-dhcp-server|named|unbound|kea-dhcp[46]|coredns)(?![\w-])",
            _I,
        ),
        "校園網路安全門禁：禁止啟動本機 DNS／DHCP 伺服器（dnsmasq / dhcpd / named / unbound）。",
    ),
    (
        re.compile(
            r"\b(?:systemctl\s+(?:start|enable|restart|reload-or-restart)(?:\s+--now)?|service)\s+"
            r"(?:dnsmasq|dhcpd|isc-dhcp-server|bind9|named|unbound|kea-dhcp[46]-server"
            r"|isc-kea-dhcp[46]-server|coredns|pihole-FTL|AdGuardHome)\b",
            _I,
        ),
        "校園網路安全門禁：禁止於 Linux／WSL 啟動 DNS／DHCP 系統服務。",
    ),
    (
        re.compile(
            r"\b(?:apt(?:-get)?|aptitude|dnf|yum|zypper|apk|pacman|brew|choco|winget|scoop|snap)\b"
            r"[^\n;&|]*(?:\b(?:install|add)\b|\s-S\w*)[^\n;&|]*(?<![\w-])"
            r"(?:dnsmasq|isc-dhcp-server|kea-dhcp[46]-server|isc-kea[\w-]*|bind9|unbound"
            r"|pi-hole|pihole|adguardhome|coredns)(?![\w-])",
            _I,
        ),
        "校園網路安全門禁：禁止安裝 DNS／DHCP 伺服器套件。",
    ),
    (
        re.compile(r"\bInstall-WindowsFeature\b[^\n;&|]*\b(?:DHCP|DNS)\b", _I),
        "校園網路安全門禁：禁止安裝 Windows DHCP／DNS 伺服器角色。",
    ),
    # --- WSL networking must stay NAT ---
    (
        re.compile(r"\bnetworkingMode\s*=\s*[\"']?(?:mirrored|bridged)\b", _I),
        "WSL 門禁：WSL 必須維持 networkingMode=nat，禁止 mirrored／bridged（會讓 WSL 服務直接出現在校園網卡上）。",
    ),
    # --- IP / MAC binding (STUST binds IP to MAC) ---
    (
        re.compile(
            r"\bSet-NetAdapter\b[^\n;&|]*-MacAddress\b"
            r"|\bSet-NetAdapterAdvancedProperty\b[^\n;&|]*(?:NetworkAddress|Network\s+Address|網路位址)"
            r"|\breg(?:\.exe)?\s+add\b[^\n;&|]*\bNetworkAddress\b|\bmacchanger\b",
            _I,
        ),
        "校園網路安全門禁：禁止變更網卡 MAC（南臺 IP 綁 MAC；冒用或未授權位址依要點第五點停權 30 天）。",
    ),
    # --- Scanners and attack tools ---
    (
        re.compile(
            r"(?<![\w-])(?:nmap|zenmap|masscan|zmap|rustscan|naabu|unicornscan|hping3?|arp-scan"
            r"|netdiscover|nbtscan|angryip|ipscan|advanced_ip_scanner|nikto|ncrack|bettercap"
            r"|ettercap|arpspoof)(?![\w-])",
            _I,
        ),
        SCAN_REASON,
    ),
    (
        re.compile(r"(?<![\w-])(?:nc|ncat|netcat)(?:\.exe)?\s+(?:[^\n;&|]*\s)?-[a-zA-Z]*z", _I),
        SCAN_REASON,
    ),
    (
        re.compile(r"(?<![\w-])fping(?:\.exe)?\b[^\n;&|]*\s(?:-[a-zA-Z]*g\b|--generate\b)", _I),
        SCAN_REASON,
    ),
    # --- P2P ---
    (
        re.compile(
            r"(?<![\w-])(?:qbittorrent(?:-nox)?|transmission-(?:cli|daemon|remote|gtk|qt|create)"
            r"|deluged?|deluge-console|rtorrent|webtorrent|ktorrent|utorrent|bittorrent|vuze"
            r"|frostwire|tixati|biglybt)(?![\w-])|magnet:\?xt=",
            _I,
        ),
        P2P_REASON,
    ),
    (
        re.compile(
            r"(?<![\w-])aria2c(?:\.exe)?\b[^\n;&|]*(?:\.torrent\b|magnet:|--enable-dht\b|--seed-time\b)", _I
        ),
        P2P_REASON,
    ),
    # --- Ping floods and sweeps ("tailscale ping" is rewritten to "tailscale tsping" first) ---
    (
        re.compile(
            r"\bping(?:\.exe)?\b[^\n;&|]*?(?:\s-[tf](?=[\s;&|]|$)|\s-[ls]\s+(?:[5-9]\d{2}|\d{4,})\b"
            r"|\s-[nc]\s+(?:[2-9]\d|\d{3,})\b|\s-i\s+0?\.\d)",
            _I,
        ),
        "校園網路安全門禁：禁止無限 ping（-t）、洪泛 ping（-f）、大封包或高次數 ping（>=20）。",
    ),
    (
        re.compile(
            r"\bTest-Connection\b[^\n;&|]*(?:-Count\s+(?:[2-9]\d|\d{3,})\b|-Continuous\b"
            r"|-BufferSize\s+(?:[5-9]\d{2}|\d{4,})\b)",
            _I,
        ),
        "校園網路安全門禁：禁止高次數／持續／大封包 Test-Connection 探測。",
    ),
    (
        re.compile(
            r"(?:\bfor\s*(?:\(|\$?\w+\s+in\b|/[lf]\b)|\bforeach\s*\(|\bForEach-Object\b|%\s*\{|\bwhile\b"
            r"|\buntil\b|\bseq\s+\d|\b\d+\s*\.\.\s*(?:\d+|\$\w+)|\bxargs\b|\bparallel\b)"
            r"[^\n]*?(?:\bping(?:\.exe)?\b|\bTest-Connection\b|\bTest-NetConnection\b|\bTcpClient\b"
            r"|\bfping\b|(?<![\d.])(?:\d{1,3}\.){3}(?:\$\{?\w+|%\w+))",
            _I,
        ),
        "校園網路安全門禁：禁止迴圈批次 ping／埠探測／子網段掃描（南臺：掃描即停權）。",
    ),
)

NETWORK_FORCE_ASK_PATTERNS: Tuple[Tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(r"(?:^\s*|[;&|(\n]\s*)(?:sudo\s+)?(?:ssh|scp|sftp|sshfs)(?:\.exe)?\s+", _I),
        "校園網路安全門禁：執行 SSH/SCP/SFTP 前須人工確認目標為 Tailscale 網段（100.64.0.0/10）而非校園 IP。",
    ),
    (
        re.compile(r"\brsync\b[^\n;&|]*(?:\s-e\s+[\"']?ssh\b|\s[\w.-]+@[\w.-]+:)", _I),
        "校園網路安全門禁：rsync over SSH 前須人工確認目標為 Tailscale 網段。",
    ),
    (
        re.compile(r"\btailscale(?:\.exe)?\s+(?:up|set)\b[^\n;&|]*--ssh(?!\s*=\s*false\b)", _I),
        "校園網路安全門禁：啟用 Tailscale SSH 前須人工確認 ACL 與隔離範圍。",
    ),
    (
        re.compile(
            r"\b(?:Start-Service|Set-Service|Add-WindowsCapability|Enable-WindowsOptionalFeature"
            r"|systemctl\s+(?:start|enable|restart)|service)\b[^\n;&|]*"
            r"(?:sshd|OpenSSH\.Server|(?<![\w-])ssh(?![\w-]))",
            _I,
        ),
        "校園網路安全門禁：安裝或啟用 SSH 服務前須人工確認防火牆已鎖定僅限 Tailscale 介面。",
    ),
    (
        re.compile(
            r"\b(?:apt(?:-get)?|aptitude|dnf|yum|zypper|apk|pacman|brew)\b[^\n;&|]*"
            r"(?:\b(?:install|add)\b|\s-S\w*)[^\n;&|]*\bopenssh-server\b",
            _I,
        ),
        "校園網路安全門禁：安裝 openssh-server 前須人工確認（WSL 維持 NAT，不得 portproxy 到 0.0.0.0）。",
    ),
    (
        re.compile(
            r"\btailscale(?:\.exe)?\s+(?:down|logout)\b"
            r"|\btailscale(?:\.exe)?\s+up\b[^\n;&|]*--(?:reset|force-reauth)\b"
            r"|\btailscale(?:\.exe)?\s+(?:up|set)\b[^\n;&|]*--shields-up(?!\s*=\s*false\b)"
            r"|\b(?:Stop-Service|Restart-Service|Set-Service)\b[^\n;&|]*\bTailscale\b"
            r"|\bipconfig(?:\.exe)?\s+/release6?\b|\b(?:Disable|Restart)-NetAdapter\b",
            _I,
        ),
        "遠端連線門禁：此操作可能中斷 Tailscale 或校園網路連線，人在校外時會連不回這台，須人工確認。",
    ),
    (
        re.compile(r"\b(?:Set-Service|Stop-Service|sc(?:\.exe)?\s+(?:config|stop))\b[^\n;&|]*\bSharedAccess\b", _I),
        "校園網路安全門禁：SharedAccess 只可保持「手動」（供 WSL／Hyper-V 內部 NAT）；變更前須人工確認不會讓 WSL 網路失效。",
    ),
    (
        re.compile(
            r"\b(?:New-NetIPAddress|Set-NetIPAddress|Remove-NetIPAddress|New-NetRoute|Remove-NetRoute|Set-NetRoute)\b"
            r"|\bSet-NetIPInterface\b[^\n;&|]*-Dhcp\s+[\"']?Disabled\b"
            r"|\bnetsh(?:\.exe)?\s+(?:interface|int)\s+(?:ip|ipv4|ipv6)\s+(?:set|add)\s+address\b",
            _I,
        ),
        "校園網路安全門禁：南臺要求 IP 與 DNS 設為自動取得（IP 綁 MAC）；改用靜態或未經授權的位址依要點第五點停權 30 天，須人工確認。",
    ),
    (
        re.compile(
            r"\b(?:New-NetNat|Remove-NetNat)\b"
            r"|\bsysctl\b[^\n;&|]*\bnet\.ipv[46]\.(?:ip_forward|conf\.\S+\.forwarding)\s*=\s*1\b",
            _I,
        ),
        "校園網路安全門禁：建立 NAT／開啟 IP 轉送前須人工確認只用於 WSL／Hyper-V 內部網路。",
    ),
    (
        re.compile(r"\bwsl(?:\.exe)?\s+(?:--unregister|--uninstall)\b", _I),
        "WSL 門禁：--unregister／--uninstall 會刪除整個 Linux 發行版資料，須人工確認。",
    ),
    (
        re.compile(r"\b(?:Set-ItemProperty|New-ItemProperty|reg(?:\.exe)?\s+add)\b[^\n;&|]*\bfDenyTSConnections\b", _I),
        "校園網路安全門禁：啟用遠端桌面前須人工確認 3389 只對 Tailscale 開放（CampusGuard-Block-RDP-In 保持啟用）。",
    ),
    (
        re.compile(r"\bipfs\s+daemon\b|(?<![\w-])(?:syncthing|resilio)(?![\w-])", _I),
        "校園網路安全門禁：南臺一律禁止 P2P 類型軟體；IPFS／Syncthing 等點對點同步須人工確認已申請。",
    ),
    (
        re.compile(
            r"\bufw\s+allow\b|\bfirewall-cmd\b[^\n;&|]*--add-(?:port|service)\b|\biptables\b[^\n;&|]*-j\s+ACCEPT\b",
            _I,
        ),
        "校園網路安全門禁：開放 Linux 防火牆埠前須人工確認僅限 Tailscale 介面（如 ufw allow in on tailscale0）。",
    ),
    (
        re.compile(
            r"\b(?:New-NetFirewallRule|Set-NetFirewallRule|Enable-NetFirewallRule|Disable-NetFirewallRule"
            r"|Remove-NetFirewallRule|Set-NetFirewall\w*Filter|New-NetFirewallHyperVRule|Set-NetFirewallHyperV\w*"
            r"|Set-NetConnectionProfile|Set-NetAdapter\w*|Set-NetIPInterface)\b"
            r"|\bnetsh(?:\.exe)?\s+(?:advfirewall|firewall|interface|int|wlan|winsock|winhttp)\b"
            r"|\broute(?:\.exe)?\s+(?:add|delete|change)\b|\bip\s+route\s+(?:add|del|replace)\b",
            _I,
        ),
        "校園網路安全門禁：變更防火牆、網卡、路由或代理設定前須人工確認不暴露校園網卡（乙太網路保持 Public）。",
    ),
    (
        re.compile(r"\b(?:Set-DnsClient\w*|Add-DnsClient\w*|Register-DnsClient)\b|\bresolvectl\s+(?:dns|domain|revert)\b", _I),
        "校園網路安全門禁：DNS 設定變更須人工確認仍使用學校 DNS（南臺 120.117.2.1／120.117.2.2）。",
    ),
)

GENERAL_FORCE_ASK_PATTERNS: Tuple[Tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bgit\s+push\b", _I), "推送至遠端倉庫前須人工確認。"),
    (re.compile(r"\bgit\s+reset\s+--hard\b", _I), "硬重設 Git 狀態具破壞性，須人工確認。"),
    (re.compile(r"\bgh\s+repo\s+create\b", _I), "建立遠端 GitHub 倉庫須人工確認名稱與權限。"),
    (re.compile(r"\bfirebase\s+deploy\b", _I), "部署至 Firebase 雲端須人工確認。"),
)

# Backward-compatible alias (older tests and docs refer to FORCE_ASK_CMD_PATTERNS).
FORCE_ASK_CMD_PATTERNS = GENERAL_FORCE_ASK_PATTERNS + NETWORK_FORCE_ASK_PATTERNS

TAILSCALE_CGNAT_RE = re.compile(
    r"^100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.(?:25[0-5]|2[0-4]\d|[01]?\d?\d)\.(?:25[0-5]|2[0-4]\d|[01]?\d?\d)$"
)
TAILSCALE_HOST_RE = re.compile(r"^[a-z0-9][a-z0-9\-]*(?:\.[a-z0-9\-]+)*\.ts\.net$", re.IGNORECASE)
TAILSCALE_V6_NET = ipaddress.ip_network("fd7a:115c:a1e0::/48")
SAFE_LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})

TAILSCALE_PING_RE = re.compile(r"\btailscale(?:\.exe)?\s+ping\b", re.IGNORECASE)
PING_INVOKE_RE = re.compile(r"\b(?:ping(?:\.exe)?|Test-Connection|Test-NetConnection)\b", re.IGNORECASE)
PING_FLAGS_WITH_VALUE = frozenset(
    {
        "-n",
        "-c",
        "-w",
        "-l",
        "-i",
        "-t",
        "-s",
        "-v",
        "-r",
        "-k",
        "-j",
        "-p",
        "-S",
        "-I",
        "-W",
        "-count",
        "-buffersize",
        "-delay",
        "-ttl",
        "-timeoutseconds",
        "-port",
        "-informationlevel",
    }
)

SHELL_META_CHARS = (";", "&", "|", "`", "$(", ">", "<", "\n", "\r")

SAFE_VERIFY_CMD_RE = re.compile(
    r"^(?:"
    r"python3?\s+scripts/workspace_doctor\.py(?:\s|$)"
    r"|python3?\s+scripts/check_[A-Za-z0-9_.\-/]*(?:\s|$)"
    r"|python3?\s+-m\s+unittest(?:\s|$)"
    r"|pytest(?:\s|$)"
    r")"
)

# ---------------------------------------------------------------------------
# Data-only argument scrubbing (reduces false positives on documentation work)
# ---------------------------------------------------------------------------
DATA_ONLY_COMMANDS = frozenset(
    {
        "grep",
        "egrep",
        "fgrep",
        "rg",
        "ag",
        "ack",
        "findstr",
        "select-string",
        "sls",
        "cat",
        "head",
        "tail",
        "less",
        "more",
        "wc",
        "ls",
        "dir",
        "type",
        "stat",
        "file",
        "get-content",
        "gc",
        "get-childitem",
        "gci",
        "get-item",
        "test-path",
        "resolve-path",
        "sha256sum",
        "md5sum",
        "get-filehash",
    }
)
GIT_DATA_SUBCOMMANDS = frozenset(
    {"commit", "log", "show", "diff", "grep", "blame", "shortlog", "add", "status", "rm", "mv", "restore"}
)
GH_DATA_SUBCOMMANDS = frozenset({"pr", "issue", "release"})
COMMAND_PREFIX_WORDS = frozenset({"sudo", "command", "env", "time", "nohup", "exec", "&", "."})
ENV_ASSIGN_RE = re.compile(r"^[A-Za-z_]\w*=")
UNSAFE_SCRUB_MARKERS = ("$(", "`", "<(", ">(", ">", "<<")
PIPE_TO_INTERPRETER_RE = re.compile(
    r"\|\s*(?:sudo\s+)?(?:sh|bash|zsh|dash|ksh|fish|pwsh|powershell|cmd|iex|Invoke-Expression|xargs"
    r"|python3?|py|node|perl|ruby)(?:\.exe)?\b",
    re.IGNORECASE,
)
# Claude Code's commit idiom: git commit -m "$(cat <<'EOF' ... EOF\n)"
COMMIT_SUBST_HEREDOC_RE = re.compile(
    r"(\bgit\b[^\n;&|]*?\bcommit\b[^\n]*?)\$\(\s*cat\s+<<-?\s*(['\"]?)([A-Za-z_]\w*)\2[^\n]*\n.*?\n[ \t]*\3[ \t]*\n?\s*\)",
    re.DOTALL,
)
# git commit -F - <<'EOF' ... EOF
COMMIT_STDIN_HEREDOC_RE = re.compile(
    r"(\bgit\b[^\n;&|]*?\bcommit\b[^\n]*?<<-?\s*(['\"]?)([A-Za-z_]\w*)\2[^\n]*)\n.*?\n[ \t]*\3[ \t]*(?=\n|$)",
    re.DOTALL,
)

# ---------------------------------------------------------------------------
# Function-based campus checks
# ---------------------------------------------------------------------------
IPV4_RE = re.compile(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?![\w.])")
IPV6_CANDIDATE_RE = re.compile(r"(?<![\w:.])(?:[0-9A-Fa-f]{0,4}:){2,7}[0-9A-Fa-f]{0,4}(?![\w:.])")
NAMESERVER_RE = re.compile(r"\bnameserver\s+\[?([0-9A-Fa-f:.]+)", re.IGNORECASE)
DNS_SET_RE = re.compile(
    r"\bSet-DnsClientServerAddress\b"
    r"|\bnetsh(?:\.exe)?\s+(?:interface|int)\s+(?:ip|ipv4|ipv6)\s+(?:set|add)\s+dns(?:servers?)?\b"
    r"|\bresolvectl\s+dns\b|\bsystemd-resolve\b[^\n;&|]*--set-dns\b|\bnmcli\b[^\n;&|]*\bipv[46]\.dns\b"
    r"|\b(?:Add|Set)-DnsClientNrptRule\b|\b(?:Add|Set)-DnsClientDohServerAddress\b"
    r"|\bnetworksetup\b[^\n;&|]*-setdnsservers\b",
    re.IGNORECASE,
)
RESOLV_WRITE_RE = re.compile(
    r">{1,2}\s*[\"']?[^\s\"';&|]*resolv\.conf\b"
    r"|\b(?:tee|cp|mv|ln|install|truncate|rm|unlink|chattr|Set-Content|Add-Content|Out-File|New-Item"
    r"|Copy-Item|Move-Item|Remove-Item)\b[^\n;&|]*resolv\.conf\b"
    r"|\bsed\b(?=[^\n;&|]*\s-i)[^\n;&|]*resolv\.conf\b",
    re.IGNORECASE,
)
WSL_CONFIG_MENTION_RE = re.compile(r"\.wslconfig\b|\bwsl\.conf\b", re.IGNORECASE)
WSL_NET_MODE_RE = re.compile(r"\bnetworkingMode\s*=\s*[\"']?(\w+)", re.IGNORECASE)
WSL_FIREWALL_OFF_RE = re.compile(r"(?<![\w.])firewall\s*=\s*[\"']?(?:false|0|off|no)\b", re.IGNORECASE)
WSL_VMSWITCH_RE = re.compile(r"\bvmSwitch\s*=\s*[\"']?\w", re.IGNORECASE)
WSL_DNS_TUNNEL_OFF_RE = re.compile(r"\bdnsTunneling\s*=\s*[\"']?(?:false|0|off|no)\b", re.IGNORECASE)
WSL_GEN_RESOLV_OFF_RE = re.compile(r"\bgenerateResolvConf\s*=\s*[\"']?(?:false|0|off|no)\b", re.IGNORECASE)

NEW_FW_RULE_RE = re.compile(r"\bNew-NetFirewallRule\b", re.IGNORECASE)
SET_FW_RULE_RE = re.compile(r"\bSet-NetFirewallRule\b", re.IGNORECASE)
PORT_FILTER_RE = re.compile(r"\bSet-NetFirewallPortFilter\b", re.IGNORECASE)
NETSH_FW_RULE_RE = re.compile(r"\bnetsh(?:\.exe)?\s+advfirewall\s+firewall\s+(?:add|set)\s+rule\b", re.IGNORECASE)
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
PROFILE_ARG_RE = re.compile(r"-Profile\s+([^\n;&|]*?)(?=\s+-[A-Za-z]|$)|\bprofile\s*=\s*([\w,]+)", re.IGNORECASE)
TAILSCALE_IF_RE = re.compile(r"-InterfaceAlias\s+[\"'(@]*Tailscale\b", re.IGNORECASE)
TAILNET_REMOTE_RE = re.compile(
    r"(?:-RemoteAddress\s+|\bremoteip\s*=\s*)[\"'(@]*100\.64\.0\.0/(?:10|255\.192\.0\.0)\b", re.IGNORECASE
)
PORTPROXY_RE = re.compile(r"\bnetsh(?:\.exe)?\s+(?:interface|int)\s+portproxy\s+(?:add|set)\b", re.IGNORECASE)
LISTEN_ADDR_RE = re.compile(r"\blistenaddress\s*=\s*[\"']?([^\s\"';&|]+)", re.IGNORECASE)
CONTAINER_CLI_RE = re.compile(r"(?<![\w-])(?:docker|podman|nerdctl)(?:\.exe)?\b", re.IGNORECASE)
PUBLISH_RE = re.compile(r"(?:\s-p|\s--publish)(?:\s+|=)[\"']?([^\s\"']+)", re.IGNORECASE)
SENSITIVE_HOST_PORTS = (22, 53, 67, 68, 3389)


def _deny(reason: str) -> Decision:
    return {"decision": "deny", "reason": reason}


def _force_ask(reason: str) -> Decision:
    return {"decision": "force_ask", "reason": reason}


def _ask(reason: str) -> Decision:
    return {"decision": "ask", "reason": reason}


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


def _is_sensitive_filename(file_path: Path) -> Optional[str]:
    name_lower = file_path.name.lower()
    env_prefix = ".env"
    if name_lower == env_prefix or (
        name_lower.startswith(env_prefix + ".") and name_lower != env_prefix + ".example"
    ):
        return f"禁止存取敏感環境變數檔：{file_path.name}"
    if file_path.suffix.lower() in {".pem", ".key"}:
        return f"禁止存取私鑰憑證檔：{file_path.name}"
    if "firebase-adminsdk" in name_lower and name_lower.endswith(".json"):
        return f"禁止存取 Firebase Admin SDK 私鑰：{file_path.name}"
    if SERVICE_ACCOUNT_RE.search(name_lower):
        return f"禁止存取 Service Account 憑證檔：{file_path.name}"
    return None


def _resolve_under_root(raw_path: str, project_root: Path) -> Tuple[Path, bool]:
    p = Path(raw_path)
    if not p.is_absolute():
        p = project_root / p
    resolved = p.resolve()
    root_resolved = project_root.resolve()
    try:
        resolved.relative_to(root_resolved)
        return resolved, True
    except ValueError:
        return resolved, False


def _is_readonly_asset_path(raw_path: str, resolved_path: Path, project_root: Path) -> bool:
    root_resolved = project_root.resolve()
    parts_to_check = list(Path(raw_path).parts)
    try:
        rel = resolved_path.relative_to(root_resolved)
        parts_to_check.extend(rel.parts)
    except ValueError:
        parts_to_check.extend(resolved_path.parts)
    for part in parts_to_check:
        if part.lower() in READONLY_DIR_NAMES or part in READONLY_DIR_NAMES:
            return True
    return False


def _evaluate_file_tool(tool_name: str, args: Dict[str, Any], project_root: Path) -> Decision:
    raw_path = _extract_target_path(args)
    if not raw_path:
        return _ask("未提供明確檔案路徑，交由權限策略確認。")

    resolved_path, in_workspace = _resolve_under_root(raw_path, project_root)
    sensitive_reason = _is_sensitive_filename(resolved_path)
    if sensitive_reason:
        return _deny(sensitive_reason)

    if tool_name in WRITE_TOOLS and _is_readonly_asset_path(raw_path, resolved_path, project_root):
        return _deny("禁止修改唯讀資產目錄（Clipping/、創作庫/）。")

    if not in_workspace:
        return _ask("目標檔案位於工作區外，請確認是否允許存取。")

    return {"decision": "allow"}


# ---------------------------------------------------------------------------
# Shell segmentation and scrubbing
# ---------------------------------------------------------------------------
def _split_segment_spans(cmd: str) -> Tuple[List[Tuple[int, int]], bool]:
    """Split a command line on ; && || | & and newlines outside quotes and $( ).

    Returns the segment spans and whether quotes and substitutions were balanced.
    """
    spans: List[Tuple[int, int]] = []
    start = 0
    i = 0
    n = len(cmd)
    quote = ""
    depth = 0
    while i < n:
        ch = cmd[i]
        if quote:
            if ch == "\\" and quote == '"' and i + 1 < n:
                i += 2
                continue
            if ch == quote:
                quote = ""
            i += 1
            continue
        if ch == "\\" and i + 1 < n:
            i += 2
            continue
        if ch in ("'", '"'):
            quote = ch
            i += 1
            continue
        if ch == "$" and i + 1 < n and cmd[i + 1] == "(":
            depth += 1
            i += 2
            continue
        if depth > 0:
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
            i += 1
            continue
        if cmd.startswith("&&", i) or cmd.startswith("||", i):
            spans.append((start, i))
            i += 2
            start = i
            continue
        if ch in ";|&\n\r":
            spans.append((start, i))
            i += 1
            start = i
            continue
        i += 1
    spans.append((start, n))
    return spans, quote == "" and depth == 0


def _segments(cmd: str) -> List[str]:
    spans, _ = _split_segment_spans(cmd)
    return [cmd[s:e] for s, e in spans if cmd[s:e].strip()]


def _data_command_head(seg: str) -> Optional[str]:
    """Return the command head if every argument of the segment is inert data, else None."""
    tokens = [t.strip("\"'") for t in seg.split()]
    i = 0
    while i < len(tokens) and (tokens[i].lower() in COMMAND_PREFIX_WORDS or ENV_ASSIGN_RE.match(tokens[i])):
        i += 1
    if i >= len(tokens):
        return None
    head = re.split(r"[\\/]", tokens[i])[-1].lower()
    if head.endswith(".exe"):
        head = head[:-4]
    if head in DATA_ONLY_COMMANDS:
        if head == "rg" and "--pre" in seg:
            return None
        return head
    if head == "git":
        j = i + 1
        while j < len(tokens) and tokens[j].startswith("-"):
            if tokens[j] == "-c":
                return None  # config overrides can run arbitrary programs
            j += 2 if tokens[j] == "-C" else 1
        if j < len(tokens) and tokens[j].lower() in GIT_DATA_SUBCOMMANDS:
            return "git " + tokens[j].lower()
        return None
    if head == "gh" and i + 1 < len(tokens) and tokens[i + 1].lower() in GH_DATA_SUBCOMMANDS:
        return "gh " + tokens[i + 1].lower()
    return None


def _scrub_data_args(cmd: str) -> str:
    """Drop inert data arguments (commit messages, grep patterns, file names) before matching."""
    text = COMMIT_SUBST_HEREDOC_RE.sub(lambda m: m.group(1) + "MSG", cmd)
    text = COMMIT_STDIN_HEREDOC_RE.sub(lambda m: m.group(1), text)
    if PIPE_TO_INTERPRETER_RE.search(text):
        return text
    spans, balanced = _split_segment_spans(text)
    if not balanced:
        return text
    out: List[str] = []
    last = 0
    for start, end in spans:
        seg = text[start:end]
        out.append(text[last:start])
        replacement = seg
        if not any(marker in seg for marker in UNSAFE_SCRUB_MARKERS):
            head = _data_command_head(seg)
            if head:
                lead = seg[: len(seg) - len(seg.lstrip())]
                replacement = lead + head + " "
        out.append(replacement)
        last = end
    out.append(text[last:])
    return "".join(out)


# ---------------------------------------------------------------------------
# IP helpers
# ---------------------------------------------------------------------------
def _normalize_ip(text: str) -> Optional[str]:
    try:
        return ipaddress.ip_address(text.strip().strip("[]")).compressed
    except ValueError:
        return None


def _allowed_dns_servers() -> frozenset:
    raw = os.environ.get("CAMPUS_DNS_SERVERS", "")
    campus = [s for s in re.split(r"[,\s;]+", raw) if s] or list(CAMPUS_DNS_DEFAULT)
    normalized = {_normalize_ip(s) for s in list(campus) + list(ALWAYS_ALLOWED_DNS)}
    normalized.discard(None)
    return frozenset(normalized)


def _extract_ips(text: str) -> List[str]:
    found: List[str] = []
    for m in IPV4_RE.finditer(text):
        ip = _normalize_ip(m.group(0))
        if ip:
            found.append(ip)
    for m in IPV6_CANDIDATE_RE.finditer(text):
        try:
            found.append(ipaddress.IPv6Address(m.group(0)).compressed)
        except ValueError:
            pass
    return found


def _is_tailnet_ip(text: str) -> bool:
    cleaned = text.strip().strip("[]\"'")
    if TAILSCALE_CGNAT_RE.match(cleaned):
        return True
    try:
        return ipaddress.ip_address(cleaned) in TAILSCALE_V6_NET
    except ValueError:
        return False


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


# ---------------------------------------------------------------------------
# Function-based checks: (net_cmd, segments) -> Optional[Decision]
# ---------------------------------------------------------------------------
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
            return _deny("校園網路安全門禁：校園實體網卡必須維持 Public；只有 Tailscale 介面可設為 Private。")
    return None


def _evaluate_dns(net_cmd: str, segments: List[str]) -> Optional[Decision]:
    allowed = _allowed_dns_servers()
    touched = False
    for seg in segments:
        if DNS_SET_RE.search(seg):
            touched = True
            bad = sorted({ip for ip in _extract_ips(seg) if ip not in allowed})
            if bad:
                return _deny(
                    "校園網路安全門禁：校內只能使用學校 DNS（南臺 120.117.2.1／120.117.2.2），"
                    f"禁止設定外部 DNS：{', '.join(bad)}。"
                )
    if RESOLV_WRITE_RE.search(net_cmd):
        touched = True
        bad = sorted(
            {ip for ip in _extract_ips(" ".join(NAMESERVER_RE.findall(net_cmd))) if ip not in allowed}
        )
        if bad:
            return _deny(
                "WSL 門禁：禁止把 resolv.conf 改成外部 DNS（"
                f"{', '.join(bad)}）；WSL 由 dnsTunneling 自動產生並指向 10.255.255.254。"
            )
    if touched:
        return _force_ask("校園網路安全門禁：DNS 設定變更須人工確認仍使用學校 DNS（南臺 120.117.2.1／120.117.2.2）。")
    return None


def _evaluate_portproxy(net_cmd: str, segments: List[str]) -> Optional[Decision]:
    for seg in segments:
        if not PORTPROXY_RE.search(seg):
            continue
        m = LISTEN_ADDR_RE.search(seg)
        addr = m.group(1).strip("[]").lower() if m else ""
        if addr in SAFE_LOCAL_HOSTS or _is_tailnet_ip(addr):
            return _force_ask("WSL 門禁：portproxy 只綁本機或 Tailscale IP，仍須人工確認。")
        return _deny(
            "WSL 門禁：netsh portproxy 必須指定 listenaddress=127.0.0.1 或 Tailscale IP，"
            "禁止省略或綁 0.0.0.0／校園 IP（會把 WSL 服務暴露到校園網卡）。"
        )
    return None


def _parse_publish(spec: str) -> Tuple[str, Optional[Tuple[int, int]]]:
    spec = spec.strip("\"'")
    ip = ""
    if spec.startswith("["):
        end = spec.find("]")
        if end == -1:
            return "", None
        ip = spec[1:end]
        parts = spec[end + 2 :].split(":")
        if len(parts) < 2:
            return ip, None
        host = parts[0]
    else:
        parts = spec.split(":")
        if len(parts) == 3:
            ip, host = parts[0], parts[1]
        elif len(parts) == 2:
            host = parts[0]
        else:
            return "", None
    m = re.match(r"^(\d+)(?:-(\d+))?$", host.split("/")[0])
    if not m:
        return ip, None
    lo = int(m.group(1))
    return ip, (lo, int(m.group(2) or lo))


def _evaluate_container_publish(net_cmd: str, segments: List[str]) -> Optional[Decision]:
    for seg in segments:
        if not CONTAINER_CLI_RE.search(seg):
            continue
        for m in PUBLISH_RE.finditer(seg):
            ip, host = _parse_publish(m.group(1))
            if host is None:
                continue
            lo, hi = host
            if not any(lo <= p <= hi for p in SENSITIVE_HOST_PORTS):
                continue
            if ip.lower() in SAFE_LOCAL_HOSTS or _is_tailnet_ip(ip):
                continue
            return _deny(
                "校園網路安全門禁：禁止把容器的 22／53／67／68／3389 埠發佈到所有介面"
                "（Docker 預設綁 0.0.0.0，會在校園網卡開 SSH／DNS／DHCP／RDP）；請改綁 127.0.0.1 或 Tailscale IP。"
            )
    return None


def _evaluate_wsl_config_text(text: str) -> Optional[Decision]:
    pending: Optional[Decision] = None
    for m in WSL_NET_MODE_RE.finditer(text):
        mode = m.group(1).lower()
        if mode in {"mirrored", "bridged"}:
            return _deny(
                "WSL 門禁：WSL 必須維持 networkingMode=nat，禁止 mirrored／bridged（會讓 WSL 服務直接出現在校園網卡上）。"
            )
        if mode != "nat" and pending is None:
            pending = _force_ask(
                f"WSL 門禁：networkingMode={mode} 不是預設 NAT，須人工確認不會讓 WSL 服務出現在校園網卡上。"
            )
    if WSL_FIREWALL_OFF_RE.search(text):
        return _deny("WSL 門禁：禁止 firewall=false（關閉 WSL／Hyper-V 防火牆）。")
    if WSL_VMSWITCH_RE.search(text):
        return _deny("WSL 門禁：禁止 vmSwitch 橋接外部虛擬交換器（等同 bridged，WSL 會直接向校園 DHCP 要 IP）。")
    if pending:
        return pending
    if WSL_DNS_TUNNEL_OFF_RE.search(text) or WSL_GEN_RESOLV_OFF_RE.search(text):
        return _force_ask(
            "WSL 門禁：關閉 dnsTunneling／generateResolvConf 後 WSL 會改用自訂 DNS，須人工確認仍使用學校 DNS。"
        )
    return None


def _evaluate_wsl_in_command(net_cmd: str, segments: List[str]) -> Optional[Decision]:
    if WSL_CONFIG_MENTION_RE.search(net_cmd):
        return _evaluate_wsl_config_text(net_cmd)
    return None


COMMAND_CHECKS: Tuple[Callable[[str, List[str]], Optional[Decision]], ...] = (
    _evaluate_firewall,
    _evaluate_dns,
    _evaluate_portproxy,
    _evaluate_container_publish,
    _evaluate_wsl_in_command,
)


CONFIG_COMMENT_LINE_RE = re.compile(r"^[ \t]*[#;].*$", re.MULTILINE)


def _evaluate_network_config_write(raw_path: str, content: str) -> Optional[Decision]:
    """Gate writes to .wslconfig / wsl.conf / resolv.conf by their new (non-comment) content."""
    name = re.split(r"[\\/]", raw_path.strip().strip("\"'"))[-1].lower() if raw_path else ""
    if name not in NETWORK_CONFIG_FILENAMES:
        return None
    content = CONFIG_COMMENT_LINE_RE.sub("", content)
    if name == "resolv.conf":
        allowed = _allowed_dns_servers()
        bad = sorted({ip for ip in _extract_ips(" ".join(NAMESERVER_RE.findall(content))) if ip not in allowed})
        if bad:
            return _deny(
                f"WSL 門禁：禁止把 resolv.conf 改成外部 DNS（{', '.join(bad)}）；校內只能用學校 DNS。"
            )
        return _force_ask(
            "WSL 門禁：resolv.conf 應由 WSL（dnsTunneling）自動產生並指向 10.255.255.254；手動修改須人工確認。"
        )
    return _evaluate_wsl_config_text(content)


# ---------------------------------------------------------------------------
# Ping policy
# ---------------------------------------------------------------------------
def _is_safe_tailnet_or_local_target(target: str) -> bool:
    cleaned = target.strip().strip("\"'").rstrip(".")
    if not cleaned:
        return False
    lower = cleaned.lower()
    if lower in SAFE_LOCAL_HOSTS:
        return True
    if _is_tailnet_ip(cleaned):
        return True
    if TAILSCALE_HOST_RE.match(lower):
        return True
    return False


def _extract_ping_targets(cmd: str) -> List[str]:
    """Extract target host/IP tokens from ping / Test-Connection / Test-NetConnection commands."""
    try:
        tokens = shlex.split(cmd, posix=False)
    except ValueError:
        tokens = cmd.split()

    targets: List[str] = []
    i = 0
    in_ping = False
    while i < len(tokens):
        tok = tokens[i]
        low = tok.lower().strip("\"'")
        if low in {";", "|", "&&", "||"}:
            in_ping = False
            i += 1
            continue
        if not in_ping:
            if low in {"ping", "ping.exe", "test-connection", "test-netconnection"}:
                if i > 0 and tokens[i - 1].lower().strip("\"'") in {"tailscale", "tailscale.exe"}:
                    i += 1
                    continue
                in_ping = True
            i += 1
            continue

        if low in {"-computername", "-targetname"} and i + 1 < len(tokens):
            targets.append(tokens[i + 1].strip("\"'"))
            i += 2
            continue
        if low in PING_FLAGS_WITH_VALUE or tok in PING_FLAGS_WITH_VALUE:
            i += 2
            continue
        if tok.startswith("-") or tok.startswith("/"):
            i += 1
            continue
        targets.append(tok.strip("\"'"))
        i += 1
    return targets


def _evaluate_ping_command(net_cmd: str, segments: Optional[List[str]] = None) -> Optional[Decision]:
    """Only Tailnet (100.64.0.0/10, fd7a:115c:a1e0::/48, *.ts.net) or localhost passes without force_ask."""
    if not PING_INVOKE_RE.search(net_cmd):
        return None
    for seg in segments if segments is not None else [net_cmd]:
        if not PING_INVOKE_RE.search(seg):
            continue
        targets = _extract_ping_targets(seg)
        if not targets or not all(_is_safe_tailnet_or_local_target(t) for t in targets):
            return _force_ask(
                "校園網路安全門禁：目標非 Tailscale 網段（100.64.0.0/10 / *.ts.net）或本機。"
                "測試校園電腦連通請改用 'tailscale ping <節點>' 或對 Tailscale IP 限次 ping（-n 4 / -c 4），"
                "避免直接探測學校網段被關 IP。"
            )
    return None


# ---------------------------------------------------------------------------
# Entry points
# ---------------------------------------------------------------------------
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

    if not network_only and not any(meta in cmd for meta in SHELL_META_CHARS) and SAFE_VERIFY_CMD_RE.match(cmd):
        return {"decision": "allow"}

    return _ask("非白名單終端指令，依使用者權限策略確認後執行。")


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
        net = _evaluate_network_config_write(raw_path, "\n".join(_collect_content_strings(tool_input)))
        if net is not None:
            return net
        if network_only:
            return _ask("全域網路安全門禁只檢查網路設定檔寫入。")
        return _evaluate_file_tool("write_file", {"Path": raw_path}, project_root)

    if tool_name in CLAUDE_READ_TOOLS and not network_only:
        return _evaluate_file_tool("read_file", {"Path": str(tool_input.get("file_path") or "")}, project_root)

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


def main() -> int:
    parser = argparse.ArgumentParser(description="AntiGravity / Claude Code PreToolUse guard")
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parents[2],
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
        except Exception:  # fail open: never block Claude Code because of a guard bug
            return 0
        out = claude_hook_output(result)
        if out:
            print(out)
        return 0

    try:
        result = evaluate_pre_tool(event, args.root.resolve(), network_only=args.network_only)
    except Exception as exc:  # defer to the normal permission policy on guard bugs
        result = _ask(f"門禁腳本例外，交由權限策略確認：{type(exc).__name__}")
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
