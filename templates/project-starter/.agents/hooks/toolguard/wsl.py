"""WSL 網路設定的檢查。"""

from __future__ import annotations

import re
from typing import List, Optional

from .decision import Decision, _deny, _force_ask

WSL_CONFIG_MENTION_RE = re.compile(r"\.wslconfig\b|\bwsl\.conf\b", re.IGNORECASE)


WSL_NET_MODE_RE = re.compile(r"\bnetworkingMode\s*=\s*[\"']?(\w+)", re.IGNORECASE)


WSL_FIREWALL_OFF_RE = re.compile(
    r"(?<![\w.])firewall\s*=\s*[\"']?(?:false|0|off|no)\b", re.IGNORECASE
)


WSL_VMSWITCH_RE = re.compile(r"\bvmSwitch\s*=\s*[\"']?\w", re.IGNORECASE)


WSL_DNS_TUNNEL_OFF_RE = re.compile(
    r"\bdnsTunneling\s*=\s*[\"']?(?:false|0|off|no)\b", re.IGNORECASE
)


WSL_GEN_RESOLV_OFF_RE = re.compile(
    r"\bgenerateResolvConf\s*=\s*[\"']?(?:false|0|off|no)\b", re.IGNORECASE
)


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
        return _deny(
            "WSL 門禁：禁止 vmSwitch 橋接外部虛擬交換器（等同 bridged，WSL 會直接向校園 DHCP 要 IP）。"
        )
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
