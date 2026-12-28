"""幾條規則共用的理由文字。"""

from __future__ import annotations

import re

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
