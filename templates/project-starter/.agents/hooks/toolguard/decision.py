"""判斷結果的四種樣子。"""

from __future__ import annotations

from typing import Dict

Decision = Dict[str, str]


def _deny(reason: str) -> Decision:
    return {"decision": "deny", "reason": reason}


def _force_ask(reason: str) -> Decision:
    return {"decision": "force_ask", "reason": reason}


def _ask(reason: str) -> Decision:
    return {"decision": "ask", "reason": reason}
