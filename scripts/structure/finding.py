"""一項問題長什麼樣子。"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Finding:
    """一項不符合分工原則的地方。

    kind 是哪一種檢查，value 是量到的數字，用來和舊帳比大小。
    """

    path: str
    kind: str
    value: int
    text: str
