"""一定要人確認的指令樣式。"""

from __future__ import annotations

import re
from typing import Tuple

from .gitcmd import git_sub
from .reasons import _I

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
        re.compile(
            r"\b(?:Set-Service|Stop-Service|sc(?:\.exe)?\s+(?:config|stop))\b[^\n;&|]*\bSharedAccess\b",
            _I,
        ),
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
        re.compile(
            r"\b(?:Set-ItemProperty|New-ItemProperty|reg(?:\.exe)?\s+add)\b[^\n;&|]*\bfDenyTSConnections\b",
            _I,
        ),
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
        re.compile(
            r"\b(?:Set-DnsClient\w*|Add-DnsClient\w*|Register-DnsClient)\b|\bresolvectl\s+(?:dns|domain|revert)\b",
            _I,
        ),
        "校園網路安全門禁：DNS 設定變更須人工確認仍使用學校 DNS（南臺 120.117.2.1／120.117.2.2）。",
    ),
)


GENERAL_FORCE_ASK_PATTERNS: Tuple[Tuple[re.Pattern[str], str], ...] = (
    (re.compile(git_sub("push"), _I), "推送至遠端倉庫前須人工確認。"),
    (
        re.compile(git_sub("reset") + r"[^\n;&|]*?\s--hard\b", _I),
        "硬重設 Git 狀態具破壞性，須人工確認。",
    ),
    (re.compile(r"\bgh\s+repo\s+create\b", _I), "建立遠端 GitHub 倉庫須人工確認名稱與權限。"),
    (re.compile(r"\bfirebase\s+deploy\b", _I), "部署至 Firebase 雲端須人工確認。"),
)


# Backward-compatible alias (older tests and docs refer to FORCE_ASK_CMD_PATTERNS).
FORCE_ASK_CMD_PATTERNS = GENERAL_FORCE_ASK_PATTERNS + NETWORK_FORCE_ASK_PATTERNS
