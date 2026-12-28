"""檢查文字：章節、標題、關鍵字、社群貼文。"""

from __future__ import annotations

import re

from .pack import Pack, real_len
from .words import ALLOW, EMOJI


def needed_sections(pack: Pack) -> None:
    """必要的節（要有內容，空的不算）。"""
    find, add = pack.find, pack.add
    need = {
        "標題": ("標題",),
        "說明欄": ("說明欄",),
        "SEO 關鍵字": ("SEO", "關鍵字"),
        "社群貼文": ("社群", "臉書", "Facebook", "FB", "Threads"),
        "上傳設定／上架檢查": ("上傳設定", "checklist", "上傳前檢查", "上架檢查"),
    }

    for name, keys in need.items():
        got = find(*keys)
        add(bool(got) and sum(real_len(b) for _, b in got) >= 20, f"有「{name}」這一節而且有內容")


def titles(pack: Pack) -> None:
    """標題：剛好 10 個，第 1 個標 ★。"""
    find, add = pack.find, pack.add
    t = find("標題")
    if t:
        items = re.findall(r"^\s*(\d+)[\.、]\s*(\S.*)$", t[0][1], re.M)
        short = [
            n for n, x in items if len(re.sub(r"[★\s*`]", "", x)) < 2
        ]  # 只擋空的（只有 ★ 或一個字）；短標題如「明天會下雨」是可以的
        add(
            len(items) == 10 and not short,
            "標題剛好 10 個、每個都有寫",
            f"找到 {len(items)} 個" + (f"；空的：第 {'、'.join(short)} 個" if short else ""),
        )
        add(
            bool(items) and items[0][0] == "1" and "★" in items[0][1],
            "第 1 個標題標 ★（建議用的那一個）",
        )
        add(None, "★1 標題跟「選定的」封面主標呼應", "使用者改選封面後要重看這一條")


def keywords(pack: Pack) -> None:
    """SEO：頓號版＋逗號版，同一批詞、不重複。"""
    find, add = pack.find, pack.add
    s = find("SEO", "關鍵字")
    if s:
        body = s[0][1]
        dun_lines = [x.strip() for x in body.splitlines() if x.count("、") >= 5]
        com_lines = [
            x.strip()
            for x in body.splitlines()
            if x.count(",") + x.count("，") >= 5 and x.count("、") < 3
        ]
        com = (
            [
                k.strip()
                for k in re.split(
                    r"[,，]", re.sub(r"^[^,，]{0,12}[：:]\s*", "", max(com_lines, key=len))
                )
                if k.strip()
            ]
            if com_lines
            else []
        )
        dun = (
            [
                k.strip()
                for k in re.sub(r"^[^、]{0,12}[：:]\s*", "", max(dun_lines, key=len)).split("、")
                if k.strip()
            ]
            if dun_lines
            else []
        )
        add(bool(dun), "SEO 有頓號版")
        add(bool(com), "SEO 有「全部一次貼」的逗號版")
        if com:
            add(
                15 <= len(set(com)) <= 20 and len(set(com)) == len(com),
                "SEO 關鍵字 15–20 個、沒有重複",
                f"逗號版 {len(com)} 個、不重複的 {len(set(com))} 個",
            )
            add(
                len(",".join(com)) <= 500,
                "逗號版 ≤500 字元（YouTube 標籤欄上限）",
                f"{len(','.join(com))} 字元",
            )
        if com and dun:
            diff = sorted(set(dun) ^ set(com))
            add(
                not diff and len(dun) == len(set(dun)) == len(com),
                "頓號版與逗號版是同一批詞、都沒有重複",
                f"頓號版 {len(dun)} 個、逗號版 {len(com)} 個"
                + (f"；對不上的：{'、'.join(diff[:8])}" if diff else ""),
            )


def social_posts(pack: Pack) -> None:
    """社群貼文。"""
    find, add = pack.find, pack.add
    soc = find("社群", "臉書", "Facebook", "FB", "Threads")
    if soc:
        body = "\n".join(b for _, b in soc)
        # 貼文正文要真的有寫：照粗體小標分段，「留言」那幾段不算正文；剩下的去掉網址、hashtag 行之後還要有 30 個字（正常的貼文 150 字以上）
        segs, cur_label, cur = [], "", []
        for x in body.splitlines():
            m = re.fullmatch(r"\s*\*\*([^*]+)\*\*.*", x)
            if m:
                segs.append((cur_label, cur))
                cur_label, cur = m.group(1), []
            else:
                cur.append(x)
        segs.append((cur_label, cur))
        post = "\n".join(
            x
            for lab, ls in segs
            if "留言" not in lab and "回覆" not in lab
            for x in ls
            if not x.strip().startswith("#")
        )
        add(
            real_len(re.sub(r"https?://\S+", "", post)) >= 30,
            "社群貼文有正文（留言、回覆那幾段不算）",
        )
        em = sorted({c for c in EMOJI.findall(body) if c not in ALLOW})
        add(not em, "社群貼文沒有表情符號", "找到：" + " ".join(em) if em else "")
        if re.findall(r"https?://\S+", body):
            add(
                None,
                "社群貼文裡的網址只在「第一則留言」那一段",
                "確認貼文本文沒有（臉書本文放連結會降觸及）",
            )
        add(None, "FB／IG 貼文 150–200 字、每段 ≤3 行、結尾一個互動問題", "數一次字數")
