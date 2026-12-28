"""一律擋下的指令樣式。"""

from __future__ import annotations

import re
from typing import Tuple

from .gitcmd import FORCE_ARGUMENT, git_sub
from .reasons import _I, P2P_REASON, SCAN_REASON, SERVICE_START_REASON

# STUST campus DNS (DHCP-assigned); override with CAMPUS_DNS_SERVERS for other campuses.
CAMPUS_DNS_DEFAULT = ("120.117.2.1", "120.117.2.2")


DENY_CMD_PATTERNS: Tuple[Tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(git_sub("push") + r"[^\n;&|]*?" + FORCE_ARGUMENT, _I),
        "禁止執行強制推送（git push --force / -f / +refspec）。",
    ),
    (
        re.compile(r"\brm\s+-[a-zA-Z]*(?:r[a-zA-Z]*f|f[a-zA-Z]*r)[a-zA-Z]*\s+/(?:\s|$|\*)", _I),
        "禁止執行根目錄遞迴刪除指令（rm -rf /）。",
    ),
    # --- Tailscale: never a gateway, never routed through another gateway ---
    (
        re.compile(
            r"\btailscale(?:\.exe)?\s+(?:up|set)\b[^\n;&|]*--advertise-exit-node(?!\s*=\s*false\b)",
            _I,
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
        re.compile(
            r"\bnetsh(?:\.exe)?\s+advfirewall\s+set\b[^\n;&|]*\bfirewallpolicy\s+allowinbound\b", _I
        ),
        "校園網路安全門禁：禁止將防火牆預設入站改為允許。",
    ),
    (
        re.compile(r"\bnetsh(?:\.exe)?\s+firewall\s+set\s+opmode\b[^\n;&|]*\bdisable\b", _I),
        "校園網路安全門禁：禁止關閉 Windows 防火牆。",
    ),
    (
        re.compile(
            r"\bSet-NetFirewallProfile\b[^\n;&|]*-Enabled\s+[\"']?(?:False|\$false|0)\b", _I
        ),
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
            r"\b(?:sc|net)(?:\.exe)?\s+start\s+[\"']?(?:SharedAccess|DHCPServer|DNS(?!\s+Client))\b",
            _I,
        ),
        SERVICE_START_REASON,
    ),
    (
        re.compile(
            r"\bSet-Service\b(?=[^\n;&|]*\bSharedAccess\b)[^\n;&|]*-StartupType\s+[\"']?Automatic",
            _I,
        ),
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
            r"(?<![\w-])aria2c(?:\.exe)?\b[^\n;&|]*(?:\.torrent\b|magnet:|--enable-dht\b|--seed-time\b)",
            _I,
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
