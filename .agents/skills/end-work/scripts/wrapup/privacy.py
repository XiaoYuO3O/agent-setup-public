"""找出真名和個資。名單只存雜湊值，所以這裡看不到、也印不出名字。"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from pathlib import Path

EMAIL = re.compile(
    r"\b(?!git@|noreply@)[\w.%+-]+@(?!users\.noreply\.github\.com|example\.)[\w-]+(\.[\w-]+)*\.[A-Za-z]{2,}\b"
)
PHONE = re.compile(r"(?<![\w.])09\d{2}-?\d{3}-?\d{3}(?![\w.])")
NATIONAL_ID = re.compile(r"(?<![A-Za-z0-9])[A-Z][12]\d{8}(?![A-Za-z0-9])")


class Guard:
    """個資檢查。沒有名單時只查 email、手機和身分證字號的樣子。"""

    def __init__(self, hash_file: Path | None = None, ignore: list[int] | None = None):
        """讀取去識別化名單。

        Args:
            hash_file: 名單檔，`entries` 裡每項是 `sha256` 和 `len`。
            ignore: 不用擋的項目編號，從 1 開始，例如本來就公開的帳號名。
        """
        self._by_length: dict[int, set[str]] = {}
        if hash_file is None:
            return
        entries = json.loads(hash_file.read_text(encoding="utf-8"))["entries"]
        for number, entry in enumerate(entries, 1):
            if number not in (ignore or []):
                self._by_length.setdefault(int(entry["len"]), set()).add(entry["sha256"])

    def _has_listed_name(self, text: str) -> bool:
        plain = unicodedata.normalize("NFKC", text).casefold()
        for length, hashes in self._by_length.items():
            pieces = {plain[i : i + length] for i in range(len(plain) - length + 1)}
            if any(hashlib.sha256(piece.encode("utf-8")).hexdigest() in hashes for piece in pieces):
                return True
        return False

    def reasons(self, text: str) -> list[str]:
        """列出這段文字為什麼不能上雲。

        Args:
            text: 要檢查的文字。

        Returns:
            原因的清單，沒問題就是空的。只寫種類，不寫是哪個字。
        """
        found = [
            label
            for label, pattern in (
                ("email", EMAIL),
                ("手機號碼", PHONE),
                ("身分證字號", NATIONAL_ID),
            )
            if pattern.search(text)
        ]
        if self._has_listed_name(text):
            found.append("去識別化名單上的名字")
        return found
