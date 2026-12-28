"""找出文件提到的檔案，看在不在。"""

from __future__ import annotations

import re

SRT_REF = re.compile(r"([^\s`「」|（）()：:，,]+\.srt)", re.I)  # 副檔名不分大小寫


TXT_ANY = re.compile(r"([^\s`「」|（）()：:，,]+\.txt)", re.I)


def has_path(ref):
    return "/" in ref or "\\" in ref


def file_refs(text, bare):
    """metadata 裡提到的檔名。反引號包起來的整段都算（路徑裡可以有空白）；沒有用反引號包的才用 bare 這個樣式抓。"""
    quoted = [m.strip() for m in re.findall(r"`([^`\n]+)`", text)]
    out = {
        q
        for q in quoted
        if bare.fullmatch(q) or (bare.search(q) and bare.search(q).end() == len(q))
    }
    out |= set(bare.findall(re.sub(r"`[^`\n]+`", " ", text)))
    return sorted(out)


def bases_for(d):
    """有寫路徑的檔名，相對於哪些資料夾找：youtube/ 往上到這支片（或這個系列）的資料夾為止，不跨到別支片、不出專案。"""
    out = [d]
    for q in d.parents:
        if q.name in ("短片", "試行", "教學動畫") or (q / ".git").exists() or len(out) >= 5:
            break
        out.append(q)
    return out


def resolve(d, ref):
    """metadata 裡寫的檔名 → 實際的檔。有寫路徑的照路徑找；只有檔名的只在 youtube/ 找。找不到回 None。
    找到的檔一定要在「這支片自己的資料夾」（youtube/ 的上一層）裡面。往上幾層只是為了看懂路徑怎麼寫
    （系列片常從系列資料夾寫起，例 `s2/ep8/youtube/x.srt`）；解析出來的檔如果落在別一集、別支片或專案外，一律當成找不到。"""
    bases = bases_for(d) if has_path(ref) else [d]
    top = d.parent.resolve()
    for b in bases:
        p = b / ref
        try:
            if p.is_file() and p.resolve().is_relative_to(top):
                return p
        except OSError:
            continue
    return None
