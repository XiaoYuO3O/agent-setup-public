"""故意放錯：文字、設定、AI 標示。"""

from __future__ import annotations

import shutil

from .trial import Trial


def words(trial: Trial) -> None:
    """章節、標題、關鍵字。"""
    build, edit, expect = trial.build, trial.edit, trial.expect
    expect("好的包", build("good"), [])
    d = build("star10")
    edit(d, "1. ★ 第一個標題", "1. 第一個標題")
    edit(d, "10. 第十個測試用的標題", "10. ★ 第十個測試用的標題")
    expect("★ 標在第 10 個", d, ["第 1 個標題標 ★"])
    d = build("t9")
    edit(d, "10. 第十個測試用的標題\n", "")
    expect("標題只有 9 個", d, ["標題剛好 10 個"])
    d = build("nodun")
    edit(
        d,
        "詞一、詞二、詞三、詞四、詞五、詞六、詞七、詞八、詞九、詞十、詞十一、詞十二、詞十三、詞十四、詞十五\n",
        "",
    )
    expect("沒有頓號版", d, ["頓號版"])
    d = build("dup")
    edit(d, "詞十四,詞十五", "詞十四,詞一")
    expect("逗號版用重複的詞湊數", d, ["沒有重複"])
    d = build("diff")
    edit(d, "詞十三、詞十四、詞十五", "詞十三")
    expect("頓號版 13 個對逗號版 15 個", d, ["同一批詞"])
    d = build("t1short")
    edit(d, "1. ★ 第一個標題，跟封面主標呼應", "1. ★ 明天會下雨")
    expect("第 1 個標題只有五個字（應該通過）", d, [])
    d = build("t1empty")
    edit(d, "1. ★ 第一個標題，跟封面主標呼應", "1. ★")
    expect("第 1 個標題只有 ★ 沒有字", d, ["標題剛好 10 個"])


def social(trial: Trial) -> None:
    """社群貼文。"""
    build, edit, expect = trial.build, trial.edit, trial.expect
    d = build("emoji")
    edit(d, "你會怎麼選？", "你會怎麼選？😀")
    expect("社群貼文有表情符號", d, ["表情符號"])
    d = build("threads")
    edit(d, "## 社群貼文", "## Threads")
    edit(d, "**Facebook／Instagram**\n\n", "")
    expect("社群那一節的標題只寫 Threads（應該通過）", d, [])
    d = build("socurl")
    edit(
        d,
        "這是一則測試貼文，本文不放連結，結尾問一個問題：你會怎麼選？連結放在留言。",
        "**第一則留言**\n\nYouTube：https://youtu.be/xxxxxxxxxxx\n課程頁：https://example.com/lesson",
    )
    expect("社群貼文只剩第一則留言與網址", d, ["社群貼文有正文"])
    d = build("soccmt")
    edit(
        d,
        "這是一則測試貼文，本文不放連結，結尾問一個問題：你會怎麼選？連結放在留言。",
        "**第一則留言**\n\n這門課一共五集，從一張圖做到一支片，每一集都有作業與講義可以下載，歡迎老師帶著學生一起做。https://example.com/lesson",
    )
    expect("社群貼文沒有正文，但第一則留言寫了一段課程介紹", d, ["社群貼文有正文"])
    d = build("clock")
    edit(d, "你會怎麼選？", "你會怎麼選？⏰ 明晚八點首播")
    expect("社群貼文有 ⏰", d, ["表情符號"])
    d = build("cmdkey")
    edit(d, "你會怎麼選？", "你會怎麼選？在 Mac 上按 ⌘＋Z 復原，按 ⏎ 送出。")
    expect("社群貼文有 ⌘ 與 ⏎（一般符號，應該通過）", d, [])
    d = build("steps")
    edit(d, "你會怎麼選？", "你會怎麼選？❶ 開啟檔案，❷ 按下儲存，➀ 再確認一次 ✓")
    expect("社群貼文有步驟編號 ❶❷➀ 與 ✓（一般符號，應該通過）", d, [])
    d = build("heart")
    edit(d, "你會怎麼選？", "你會怎麼選？❤")
    expect("社群貼文有 ❤", d, ["表情符號"])
    d = build("face")
    edit(d, "你會怎麼選？", "你會怎麼選？🤣")
    expect("社群貼文有笑到流淚的臉（U+1F923）", d, ["表情符號"])
    d = build("arrows")
    edit(d, "你會怎麼選？", "你會怎麼選？檔案 ➡ 儲存，⬆ 回到最上面，→ 下一步")
    expect("社群貼文有箭頭 ➡ ⬆ →（一般用法，應該通過）", d, [])
    d = build("star2")
    edit(d, "你會怎麼選？", "你會怎麼選？⭐")
    expect("社群貼文有 ⭐", d, ["表情符號"])
    d = build("soc")
    edit(d, "這是一則測試貼文，本文不放連結，結尾問一個問題：你會怎麼選？連結放在留言。", "待補")
    expect("社群貼文是空的", d, ["社群貼文"])


def settings(trial: Trial) -> None:
    """瀏覽權限和合成內容。"""
    build, edit, expect = trial.build, trial.edit, trial.expect
    d = build("pub1")
    edit(d, "瀏覽權限：**私人**。", "瀏覽權限：公開（原為私人）。")
    expect("瀏覽權限：公開（原為私人）", d, ["瀏覽權限"])
    d = build("pub2")
    edit(d, "瀏覽權限：**私人**。", "瀏覽權限：**私人**（改為公開）。")
    expect("瀏覽權限：私人（改為公開）", d, ["瀏覽權限"])
    d = build("pub3")
    edit(d, "瀏覽權限：**私人**。", "瀏覽權限：非私人。")
    expect("瀏覽權限：非私人", d, ["瀏覽權限"])
    d = build("pub4")
    edit(d, "瀏覽權限：**私人**。", "瀏覽權限：**私人**。改為公開。")
    expect("瀏覽權限：私人。改為公開。（分成兩句）", d, ["瀏覽權限"])
    d = build("pub5")
    edit(d, "瀏覽權限：**私人**。", "瀏覽權限：**私人**。要改成公開之前先問使用者。")
    expect("瀏覽權限：私人。要改成公開之前先問使用者。（應該通過）", d, [])
    d = build("syn1")
    edit(d, "：勾**是**。", "：否。")
    expect("合成的內容：否", d, ["已變更或合成"])
    d = build("syn2")
    edit(d, "：勾**是**。", "：尚未勾是。")
    expect("合成的內容：尚未勾是", d, ["已變更或合成"])
    d = build("syn3")
    edit(d, "「已變更或合成的內容」：勾**是**。", "")
    expect("沒有寫合成的內容那一項", d, ["已變更或合成"])
    d = build("syshort")
    edit(d, "「已變更或合成的內容」：勾**是**。", "合成的內容：勾是。")
    expect("寫成「合成的內容：勾是」（應該通過）", d, [])
    d = build("sameline")
    edit(
        d,
        "- 瀏覽權限：**私人**。觀眾：非兒童內容。「已變更或合成的內容」：勾**是**。",
        "- 瀏覽權限：私人。兒童內容：否。已變更或合成的內容：勾是。",
    )
    expect("同一行寫「兒童內容：否。已變更或合成的內容：勾是。」（應該通過）", d, [])
    d = build("pvdef")
    edit(d, "瀏覽權限：**私人**。", "瀏覽權限：預設私人。")
    expect("瀏覽權限：預設私人（應該通過）", d, [])


def notice(trial: Trial) -> None:
    """AI 標示和說明欄 txt。"""
    build, edit, expect = trial.build, trial.edit, trial.expect
    d = build("ai")
    (d / "說明欄_含免責聲明.txt").write_text("沒有標示的說明欄", encoding="utf-8")
    (d / "社群草稿.txt").write_text("全片 AI 生成", encoding="utf-8")
    expect("說明欄 txt 沒有 AI 標示（別的 txt 有）", d, ["AI 生成標示"])
    d = build("txtlost")
    (d / "說明欄_含免責聲明.txt").unlink()
    edit(d, "內容取自成片台詞。", "內容取自成片台詞。本片為 AI 生成內容。")
    expect("指名的說明欄 txt 不見了（本頁有 AI 標示也不行）", d, ["說明欄 txt 找得到"])
    d = build("txtname")
    edit(d, "| 說明欄 | `說明欄_含免責聲明.txt` |", "| 說明欄 | `description.txt` |")
    edit(
        d,
        "全文在 `說明欄_含免責聲明.txt`。",
        "全文在 `description.txt`。本片畫面與配音皆由 AI 生成。",
    )
    expect(
        "說明欄一節指名 description.txt 但檔案不存在（本頁有聲明也不行）", d, ["說明欄 txt 找得到"]
    )
    d = build("txtname2")
    edit(d, "| 說明欄 | `說明欄_含免責聲明.txt` |", "| 說明欄 | `description.txt` |")
    edit(d, "全文在 `說明欄_含免責聲明.txt`。", "全文在 `description.txt`。")
    shutil.move(str(d / "說明欄_含免責聲明.txt"), str(d / "description.txt"))
    expect("說明欄另存成 description.txt 而且有聲明（應該通過）", d, [])
    d = build("txtcase")
    edit(d, "| 說明欄 | `說明欄_含免責聲明.txt` |", "| 說明欄 | `description.TXT` |")
    edit(
        d,
        "全文在 `說明欄_含免責聲明.txt`。",
        "全文在 `description.TXT`。本片畫面與配音皆由 AI 生成。",
    )
    expect("說明欄一節指名 description.TXT（大寫副檔名）但檔案不存在", d, ["說明欄 txt 找得到"])
    d = build("txtpath")
    edit(d, "| 說明欄 | `說明欄_含免責聲明.txt` |", "| 說明欄 | `新版/說明欄_含免責聲明.txt` |")
    edit(d, "全文在 `說明欄_含免責聲明.txt`。", "全文在 `新版/說明欄_含免責聲明.txt`。")
    expect("指名 新版/ 底下的說明欄 txt 不存在（youtube/ 有同名舊檔）", d, ["說明欄 txt 找得到"])


def notice_wording(trial: Trial) -> None:
    """AI 標示的句型：聲明才算，只是提到不算。"""
    build, edit, expect = trial.build, trial.edit, trial.expect
    d = build("aihead")
    (d / "說明欄_含免責聲明.txt").write_text(
        "這是說明欄全文。\n【AI 使用聲明】\n\n#標籤", encoding="utf-8"
    )
    expect("說明欄只有「AI 使用聲明」小標、沒有聲明", d, ["AI 生成標示"])
    d = build("aitopic")
    (d / "說明欄_含免責聲明.txt").write_text(
        "本集教你辨識 AI 生成圖片的三個方法。\n#標籤", encoding="utf-8"
    )
    expect("說明欄只是內容提到 AI 生成，沒有本片的聲明", d, ["AI 生成標示"])
    d = build("aitopic2")
    (d / "說明欄_含免責聲明.txt").write_text(
        "本片教你辨識 AI 生成圖片的三個方法。\n#標籤", encoding="utf-8"
    )
    expect("說明欄寫「本片教你辨識 AI 生成圖片」，不是聲明", d, ["AI 生成標示"])
    d = build("aitopic3")
    (d / "說明欄_含免責聲明.txt").write_text(
        "本片教你判斷一張照片是否由 AI 生成。\n#標籤", encoding="utf-8"
    )
    expect("說明欄寫「本片教你判斷一張照片是否由 AI 生成」，不是聲明", d, ["AI 生成標示"])
    for k, s in enumerate(
        (
            "本片的影像與聲音由 AI 生成。",
            "本片的影像、歌曲與人物皆由 AI 生成，人物為虛構角色。",
            "本片為 AI 生成內容。",
            "本片畫面、音效與配音皆由 AI 生成，非真人演出。",
            "本片的動畫、旁白、配樂與主持人影像皆由 AI 生成。",
        )
    ):
        d = build(f"aiok2{k}")
        (d / "說明欄_含免責聲明.txt").write_text("說明欄全文。\n" + s, encoding="utf-8")
        expect(f"實際用過的聲明句型 {k + 4}（應該通過）", d, [])
    for k, s in enumerate(
        (
            "本片畫面、影片與配音皆由 AI 生成，非真人演出。",
            "本片的片例、角色都是 AI 生成，不是真人演出。",
            "（全片 AI 生成）",
        )
    ):
        d = build(f"aiok{k}")
        (d / "說明欄_含免責聲明.txt").write_text("說明欄全文。\n" + s, encoding="utf-8")
        expect(f"實際用過的聲明句型 {k + 1}（應該通過）", d, [])
    d = build("txt2")
    edit(
        d,
        "全文在 `說明欄_含免責聲明.txt`。",
        "全文在 `說明欄_含免責聲明.txt`，草稿在 `說明欄_草稿.txt`。",
    )
    (d / "說明欄_草稿.txt").write_text("本片為 AI 生成內容。", encoding="utf-8")
    (d / "說明欄_含免責聲明.txt").write_text("實際上傳版，漏了標示。", encoding="utf-8")
    expect("兩份說明欄 txt：草稿有 AI 標示、實際上傳版沒有", d, ["AI 生成標示"])
