"""DNS 設定的檢查。"""

from __future__ import annotations

import re
from typing import List, Optional

from .addresses import _allowed_dns_servers, _extract_ips
from .decision import Decision, _deny, _force_ask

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
            {
                ip
                for ip in _extract_ips(" ".join(NAMESERVER_RE.findall(net_cmd)))
                if ip not in allowed
            }
        )
        if bad:
            return _deny(
                "WSL 門禁：禁止把 resolv.conf 改成外部 DNS（"
                f"{', '.join(bad)}）；WSL 由 dnsTunneling 自動產生並指向 10.255.255.254。"
            )
    if touched:
        return _force_ask(
            "校園網路安全門禁：DNS 設定變更須人工確認仍使用學校 DNS（南臺 120.117.2.1／120.117.2.2）。"
        )
    return None
