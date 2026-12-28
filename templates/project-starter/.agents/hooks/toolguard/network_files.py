"""寫入網路設定檔的檢查。"""

from __future__ import annotations

import re
from typing import Optional

from .addresses import _allowed_dns_servers, _extract_ips
from .decision import Decision, _deny, _force_ask
from .dns import NAMESERVER_RE
from .wsl import _evaluate_wsl_config_text

NETWORK_CONFIG_FILENAMES = frozenset({".wslconfig", "wsl.conf", "resolv.conf"})


CONFIG_COMMENT_LINE_RE = re.compile(r"^[ \t]*[#;].*$", re.MULTILINE)


def _evaluate_network_config_write(raw_path: str, content: str) -> Optional[Decision]:
    """Gate writes to .wslconfig / wsl.conf / resolv.conf by their new (non-comment) content."""
    name = re.split(r"[\\/]", raw_path.strip().strip("\"'"))[-1].lower() if raw_path else ""
    if name not in NETWORK_CONFIG_FILENAMES:
        return None
    content = CONFIG_COMMENT_LINE_RE.sub("", content)
    if name == "resolv.conf":
        allowed = _allowed_dns_servers()
        bad = sorted(
            {
                ip
                for ip in _extract_ips(" ".join(NAMESERVER_RE.findall(content)))
                if ip not in allowed
            }
        )
        if bad:
            return _deny(
                f"WSL 門禁：禁止把 resolv.conf 改成外部 DNS（{', '.join(bad)}）；校內只能用學校 DNS。"
            )
        return _force_ask(
            "WSL 門禁：resolv.conf 應由 WSL（dnsTunneling）自動產生並指向 10.255.255.254；手動修改須人工確認。"
        )
    return _evaluate_wsl_config_text(content)
