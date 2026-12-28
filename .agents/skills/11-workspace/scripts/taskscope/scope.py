"""寫入範圍怎麼寫、兩個範圍有沒有重疊。"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from .report import EnvError

SHARED_INDEX_FILES = ("handoff.md",)


WILDCARDS = set("*?[]")


# ---------------------------------------------------------------- 路徑正規化與比對
def norm_path(p: str) -> str:
    """POSIX 形式＋NFC；去掉開頭 ./ 與重複的 /。保留結尾 /（資料夾記號）。"""
    s = unicodedata.normalize("NFC", p.strip().replace("\\", "/"))
    while s.startswith("./"):
        s = s[2:]
    return re.sub(r"/{2,}", "/", s)


def key(p: str) -> str:
    return p.casefold()


@dataclass(frozen=True)
class ScopeEntry:
    raw: str
    path: str  # 正規化後；資料夾以 / 結尾
    is_dir: bool

    def covers(self, changed: str) -> bool:
        c = key(changed)
        return c.startswith(key(self.path)) if self.is_dir else c == key(self.path)


def parse_entry(raw: object) -> ScopeEntry:
    if not isinstance(raw, str) or not raw.strip():
        raise EnvError(f"write_scope 項目必須是非空字串，實際 {raw!r}")
    p = norm_path(raw)
    if not p or p == "/":
        raise EnvError(f"write_scope 項目 {raw!r} 正規化後是空的（不能把整個 repo 列為範圍）")
    if WILDCARDS & set(p):
        raise EnvError(f"write_scope 項目 {raw!r} 含萬用字元；只支援資料夾（結尾 /）或單一檔案")
    if p.startswith("/") or re.match(r"^[A-Za-z]:", p):
        raise EnvError(f"write_scope 項目 {raw!r} 是絕對路徑；請寫相對於 repo 根目錄的路徑")
    if ".." in p.rstrip("/").split("/"):
        raise EnvError(f"write_scope 項目 {raw!r} 含 ..；請寫 repo 內的路徑")
    return ScopeEntry(raw=raw.strip(), path=p, is_dir=p.endswith("/"))


def entries_overlap(a: ScopeEntry, b: ScopeEntry) -> bool:
    ka, kb = key(a.path), key(b.path)
    if a.is_dir and b.is_dir:
        return ka.startswith(kb) or kb.startswith(ka)
    if a.is_dir:
        return kb.startswith(ka)
    if b.is_dir:
        return ka.startswith(kb)
    return ka == kb
