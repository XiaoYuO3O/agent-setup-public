"""檢查字幕檔的格式和時間。"""

from __future__ import annotations

import re

TS = r"\d{1,2}:\d\d:\d\d[,.]\d{1,3}"


SRT_LINE = re.compile(TS + r"\s*-->\s*" + TS + r"(\s.*)?")


def _sec(ts):
    h, m, s = re.split(":", ts.replace(",", "."))
    return int(h) * 3600 + int(m) * 60 + float(s)


def check_srt(p):
    """回傳 (正常的段數, 有問題的段數)。逐行解析、不靠空行分段。每一段要有：序號（從 1 連號）、完整的「起 --> 訖」且起 < 訖、
    至少一行台詞。序號跳號（例 1 之後直接 3）代表中間有一段漏了時間碼、被併進前一段，算有問題。"""
    lines = [x.strip() for x in p.read_text(encoding="utf-8-sig").splitlines()]
    idx = [i for i, x in enumerate(lines) if "-->" in x]
    good = bad = 0
    for k, i in enumerate(idx):
        nxt = idx[k + 1] if k + 1 < len(idx) else len(lines)
        body = [x for x in lines[i + 1 : nxt] if x]
        if nxt < len(lines) and body and body[-1].isdigit():
            body = body[:-1]  # 下一段的序號
        num = next(
            (x for x in reversed(lines[:i]) if x), ""
        )  # 時間碼前一個非空行應該是這一段的序號
        m = SRT_LINE.fullmatch(lines[i])
        ok = bool(m) and bool(body) and num == str(k + 1)
        if ok:
            a, b = re.findall(TS, lines[i])[:2]
            ok = _sec(a) < _sec(b)
        # 這一段的台詞裡如果出現「空行＋下一段的序號＋文字（不是時間碼）」，就是下一段漏了整行時間碼、被併進來了
        seg = lines[i + 1 : nxt]
        for j in range(1, len(seg)):
            if seg[j] == str(k + 2) and seg[j - 1] == "":
                rest = [x for x in seg[j + 1 :] if x]
                # 後面接的是文字（漏了時間碼）、或什麼都沒有而且已經是檔尾（只剩一個孤伶伶的序號）
                if (rest and "-->" not in rest[0]) or (not rest and nxt == len(lines)):
                    ok = False
        good, bad = good + ok, bad + (not ok)
    return good, bad
