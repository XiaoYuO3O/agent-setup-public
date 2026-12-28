"""檢查 AI 標示和上傳設定。"""

from __future__ import annotations

import re
from pathlib import Path

from .pack import Pack
from .refs import TXT_ANY, file_refs, has_path, resolve
from .words import PV_BAD, PV_OK, SY_ANY, SY_BAD, SY_OK, plain


def ai_notice(pack: Pack) -> None:
    """AI 標示：只認「實際要貼的說明欄」——metadata 指名的說明欄 txt（缺檔算不通過）；沒有指名 txt 才看本頁的說明欄一節。"""
    find, add = pack.find, pack.add
    text = pack.text
    d = pack.folder
    # 哪些 txt 是「說明欄」：檔名有「說明欄」的、寫在「說明欄」一節裡的、或跟「說明欄」寫在同一行的（檔案表那一列）
    near = "\n".join(
        [b for _, b in find("說明欄")] + [x for x in text.splitlines() if "說明欄" in x]
    )
    named_txt = sorted(
        {n for n in file_refs(text, TXT_ANY) if "說明欄" in Path(n).name}
        | set(file_refs(near, TXT_ANY))
    )
    got_txt = {n: resolve(d, n) for n in named_txt}
    ok_txt = {Path(n).name for n, p in got_txt.items() if p is not None and has_path(n)}
    txts = [p for p in got_txt.values() if p is not None]
    # 只寫檔名的那一種，如果同一個檔名在別處寫了完整路徑而且找得到，就是同一個檔
    lost = [n for n, p in got_txt.items() if p is None and not (not has_path(n) and n in ok_txt)]
    if lost:
        add(False, "metadata 指名的說明欄 txt 找得到", "找不到：" + "、".join(lost))
    # 要有聲明本身：講「本片／全片」是 AI 生成的那一句。只有「AI 使用聲明」小標、或內容剛好提到 AI 生成（例「教你辨識 AI 生成圖片」）都不算
    # 句型照實際用過的聲明：「本片……（皆）由／都是／為 AI 生成」或「全片 AI 生成」。「本片教你辨識 AI 生成圖片」這種介紹句不算
    # 「本片」和「由 AI 生成」之間只能是在列舉片子的哪些部分（畫面、影片、配音…），不能有動詞——
    # 「本片教你判斷一張照片是否由 AI 生成」是課程介紹，不是聲明。範本裡固定的寫法：「本片畫面、影片與配音皆由 AI 生成，非真人演出。」
    part = r"(畫面|影片|影像|圖像|圖片|動畫|首幀|封面|聲音|音效|配音|對白|台詞|旁白|口白|歌曲|歌聲|歌|音樂|配樂|人物|角色|主持人|片例|素材|字幕|內容|全部|所有)"
    ai = re.compile(
        r"(本片|全片|本影片|這支影片|這支片)(的)?("
        + part
        + r"|[、，,與及和])*\s*(皆|都|均|全)?(由|是|為)\s*AI\s*(生成|製作|產生)|全片\s*AI\s*(生成|製作|產生)"
    )
    if named_txt:
        # 指名了幾份說明欄 txt，就每一份都要有（草稿有寫、實際上傳那份漏寫，不能算有）
        no_ai = [p.name for p in sorted(set(txts)) if not ai.search(p.read_text(encoding="utf-8"))]
        add(
            bool(txts) and not no_ai,
            "實際要貼的說明欄裡有 AI 生成標示",
            ("沒有標示的：" + "、".join(no_ai))
            if no_ai
            else f"查的是：{'、'.join(named_txt)}（社群貼文裡寫的不算）",
        )
        add(None, "另存的說明欄 txt 跟本頁「說明欄」一節講的是同一份", "、".join(named_txt))
    else:
        add(
            bool(ai.search("\n".join(b for _, b in find("說明欄")))),
            "實際要貼的說明欄裡有 AI 生成標示",
            "查的是：本頁「說明欄」一節（社群貼文裡寫的不算）",
        )


def upload_settings(pack: Pack) -> None:
    """上傳設定：解析實際寫的值，有矛盾的寫法也算不通過。"""
    find, add = pack.find, pack.add
    # 一行裡常寫好幾個欄位（「瀏覽權限：私人。觀眾：非兒童內容。合成的內容：勾是。」），照句號、分號切開，一個欄位一個欄位看，
    # 不然「兒童內容：否」會被當成「合成的內容：否」
    up = [
        c
        for _, b in find("上傳設定", "checklist", "上傳前檢查", "上架檢查")
        for x in b.splitlines()
        for c in re.split(r"[。；;]", plain(x))
        if c.strip()
    ]
    pv = [x for x in up if "私人" in x or "瀏覽權限" in x]
    pv_ok, pv_bad = [x for x in pv if PV_OK.search(x)], [x for x in pv if PV_BAD.search(x)]
    # 切開之後，「改為公開」「設成公開」這種指示可能自己成一句（「瀏覽權限：私人。改為公開。」），也算矛盾
    pv_bad += [
        x
        for x in up
        if x not in pv
        and re.search(r"(改|設|換|調)[成為]?\s*公開|直接公開|公開發[布佈]", x)
        and "先問" not in x
        and "不要" not in x
    ]
    add(
        bool(pv_ok) and not pv_bad,
        "上傳設定的瀏覽權限寫的是「私人」",
        f"矛盾或不是私人：{pv_bad[0].strip()[:40]}"
        if pv_bad
        else ""
        if pv_ok
        else "沒有寫「瀏覽權限：私人」或「預設私人」",
    )
    sy = [x for x in up if SY_ANY.search(x)]
    sy_ok, sy_bad = [x for x in sy if SY_OK.search(x)], [x for x in sy if SY_BAD.search(x)]
    add(
        bool(sy_ok) and not sy_bad,
        "上傳設定寫的是「已變更或合成的內容」勾是",
        f"矛盾或不是「是」：{sy_bad[0].strip()[:40]}"
        if sy_bad
        else ""
        if sy_ok
        else "沒有寫這一項勾「是」",
    )
