"""連接埠轉送和容器對外連接埠的檢查。"""

from __future__ import annotations

import re
from typing import List, Optional, Tuple

from .addresses import SAFE_LOCAL_HOSTS, _is_tailnet_ip
from .decision import Decision, _deny, _force_ask

PORTPROXY_RE = re.compile(
    r"\bnetsh(?:\.exe)?\s+(?:interface|int)\s+portproxy\s+(?:add|set)\b", re.IGNORECASE
)


LISTEN_ADDR_RE = re.compile(r"\blistenaddress\s*=\s*[\"']?([^\s\"';&|]+)", re.IGNORECASE)


CONTAINER_CLI_RE = re.compile(r"(?<![\w-])(?:docker|podman|nerdctl)(?:\.exe)?\b", re.IGNORECASE)


PUBLISH_RE = re.compile(r"(?:\s-p|\s--publish)(?:\s+|=)[\"']?([^\s\"']+)", re.IGNORECASE)


SENSITIVE_HOST_PORTS = (22, 53, 67, 68, 3389)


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
