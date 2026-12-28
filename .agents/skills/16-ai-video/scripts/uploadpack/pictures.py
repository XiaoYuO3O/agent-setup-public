"""找封面圖，去掉重複的。"""

from __future__ import annotations

import re

IMG = (".png", ".jpg", ".jpeg")


NOT_COVER = re.compile(r"overview|總覽|compare|sheet|preview|三選一|並排|contact", re.I)


def cover_candidates(d):
    """可上傳的封面候選：cover.png、cover_A／cover_B…、alternates/ 裡的圖。總覽圖、並排比較圖不算；不是剛好 16:9 的不算。"""
    from PIL import Image

    out, unreadable = [], []
    for p in list(d.glob("cover*.*")) + list((d / "alternates").glob("*.*")):
        if p.suffix.lower() not in IMG or NOT_COVER.search(p.stem):
            continue
        if p.parent == d and not re.fullmatch(r"cover([_\-][A-Za-z0-9]{1,3})?", p.stem):
            continue
        try:
            w, h = Image.open(p).size
        except Exception:  # noqa: BLE001  連檔頭都讀不了的圖：回報出去，不能默默跳過
            unreadable.append(p.name)
            continue
        if 9 * w == 16 * h:
            out.append(p)
    return out, unreadable


def distinct_images(paths):
    """「看起來不一樣」的圖有幾張：縮成 32x18 彩色，每個色版的平均差 < 6 當成同一張（同一張存成 png 和 jpg 只算一張；
    版面一樣、只換配色的三張會算成三張）。"""
    from PIL import Image

    sigs = []
    for p in paths:
        px = list(Image.open(p).convert("RGB").resize((32, 18)).tobytes())
        if not any(sum(abs(a - b) for a, b in zip(px, s)) / len(px) < 6 for s in sigs):
            sigs.append(px)
    return len(sigs)
