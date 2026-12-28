"""Ping 對象和次數的檢查。"""

from __future__ import annotations

import re
import shlex
from typing import List, Optional

from .addresses import SAFE_LOCAL_HOSTS, TAILSCALE_HOST_RE, _is_tailnet_ip
from .decision import Decision, _force_ask

TAILSCALE_PING_RE = re.compile(r"\btailscale(?:\.exe)?\s+ping\b", re.IGNORECASE)


PING_INVOKE_RE = re.compile(
    r"\b(?:ping(?:\.exe)?|Test-Connection|Test-NetConnection)\b", re.IGNORECASE
)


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


def _evaluate_ping_command(
    net_cmd: str, segments: Optional[List[str]] = None
) -> Optional[Decision]:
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
