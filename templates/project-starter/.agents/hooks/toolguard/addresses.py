"""看 IP：是不是學校 DNS、Tailscale 或本機。"""

from __future__ import annotations

import ipaddress
import os
import re
from typing import List, Optional

from .deny_rules import CAMPUS_DNS_DEFAULT

# Tailscale MagicDNS, loopback stubs and the WSL dnsTunneling resolver are always fine.
ALWAYS_ALLOWED_DNS = (
    "100.100.100.100",
    "127.0.0.1",
    "127.0.0.53",
    "10.255.255.254",
    "::1",
    "fd7a:115c:a1e0::53",
)


TAILSCALE_CGNAT_RE = re.compile(
    r"^100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.(?:25[0-5]|2[0-4]\d|[01]?\d?\d)\.(?:25[0-5]|2[0-4]\d|[01]?\d?\d)$"
)


TAILSCALE_HOST_RE = re.compile(r"^[a-z0-9][a-z0-9\-]*(?:\.[a-z0-9\-]+)*\.ts\.net$", re.IGNORECASE)


TAILSCALE_V6_NET = ipaddress.ip_network("fd7a:115c:a1e0::/48")


SAFE_LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


IPV4_RE = re.compile(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?![\w.])")


IPV6_CANDIDATE_RE = re.compile(r"(?<![\w:.])(?:[0-9A-Fa-f]{0,4}:){2,7}[0-9A-Fa-f]{0,4}(?![\w:.])")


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
