"""故意放錯：封面、字幕、檔案路徑。"""

from __future__ import annotations

import shutil

from .check import check, tally
from .samples import GOOD_SRT
from .trial import Trial


def covers(trial: Trial) -> None:
    """封面圖。"""
    from PIL import Image, ImageDraw

    build, expect = trial.build, trial.expect
    d = build("covbroken")
    raw = (d / "cover_C.jpg").read_bytes()
    (d / "cover_C.jpg").write_bytes(raw[: len(raw) // 3])
    expect("第三張封面檔頭完整、像素資料截斷", d, ["封面圖檔都讀得了"])
    d = build("covD")
    (d / "cover_D.jpg").write_bytes(b"not an image at all")
    expect("三張好的封面之外多一張檔頭壞掉的 cover_D.jpg", d, ["封面圖檔都讀得了"])
    d = build("covhue")
    for nm, col in (
        ("cover_A.jpg", (255, 0, 0)),
        ("cover_B.jpg", (0, 150, 0)),
        ("cover_C.jpg", (0, 0, 255)),
    ):
        im = Image.new("RGB", (1280, 720), (128, 128, 128))
        ImageDraw.Draw(im).rectangle([200, 150, 1080, 570], fill=col)
        im.save(d / nm)
    Image.open(d / "cover_B.jpg").save(d / "cover.png")
    expect("三張封面版面一樣、只有配色不同（應該通過）", d, [])
    d = build("cov2")
    (d / "cover_C.jpg").unlink()
    shutil.copy(d / "cover_A.jpg", d / "cover_overview.jpg")
    shutil.copy(d / "cover_B.jpg", d / "封面總覽.jpg")
    expect("只有兩張不同的封面＋總覽圖", d, ["3 張不一樣"])
    d = build("cov169")
    (d / "cover_C.jpg").unlink()
    Image.new("RGB", (1700, 1000), (10, 200, 200)).save(d / "cover_C.jpg")
    expect("第三張是 1700x1000", d, ["3 張不一樣"])
    d = build("covsz")
    Image.new("RGB", (1920, 1080), (40, 160, 60)).save(d / "cover.png")
    expect("cover.png 是 1920x1080", d, ["1280x720"])


def srt(trial: Trial) -> None:
    """字幕檔。"""
    build, edit, expect, tmp = trial.build, trial.edit, trial.expect, trial.tmp
    d = build("srt1")
    (d / "測試片_v1.srt").write_text(
        "1\n00:00:01,000 --> 00:00:02,000\n\n2\n00:00:03,000 --> 00:00:04,000\n有台詞\n",
        encoding="utf-8",
    )
    expect("srt 有一段只有時間碼", d, ["srt 每一段"])
    d = build("srt2")
    (d / "測試片_v1.srt").write_text(
        "1\n00:00:01,000 --> 00:00:02,000\n2\n00:00:03,000 --> 00:00:04,000\n有台詞\n",
        encoding="utf-8",
    )
    expect("srt 兩段之間漏空行、第一段沒有台詞", d, ["srt 每一段"])
    d = build("srt3")
    (d / "測試片_v1.srt").write_text("1\n00:00:01,000 -->\n有台詞\n", encoding="utf-8")
    expect("srt 沒有結束時間", d, ["srt 每一段"])
    d = build("srt4")
    (d / "測試片_v1.srt").write_text("", encoding="utf-8")
    expect("srt 是空檔", d, ["srt 每一段"])
    d = build("srt5")
    edit(d, "`測試片_v1.srt` | 2 句", "`cut/測試片_v1.srt` | 2 句")
    expect("指名 cut/ 底下的 srt 不存在（youtube/ 有同名舊檔）", d, ["srt 找得到"])
    d = build("srt6")
    (d / "測試片_v1.srt").unlink()
    expect("指名的 srt 不見了", d, ["srt 找得到"])
    d = build("srt7")
    (d / "測試片_v1.srt").write_text(
        "1\n00:00:01,000 --> 00:00:02,000\n第一句\n\n2\n第二句（這一段漏了時間碼）\n\n3\n00:00:05,000 --> 00:00:06,000\n第三句\n",
        encoding="utf-8",
    )
    expect("srt 中間一段漏了整行時間碼", d, ["srt 每一段"])
    d = build("srt8")
    (d / "測試片_v1.srt").write_text(
        "1\n00:00:05,000 --> 00:00:02,000\n起訖寫反\n", encoding="utf-8"
    )
    expect("srt 起訖時間寫反", d, ["srt 每一段"])
    d = build("srt9")
    edit(d, "`測試片_v1.srt` | 2 句", "`cut/測試片_v1.srt` | 2 句")
    other = tmp / "短片" / "cut"
    other.mkdir(exist_ok=True)
    (other / "測試片_v1.srt").write_text(GOOD_SRT, encoding="utf-8")
    edit(d, "上傳 `測試片_v1.srt`", "上傳 `cut/測試片_v1.srt`")
    (d / "測試片_v1.srt").unlink()
    expect("指名 cut/ 底下的 srt：這支片沒有，片資料夾外面有同路徑的舊檔", d, ["srt 找得到"])
    d = build("srt10")
    edit(d, "`測試片_v1.srt` | 2 句", "`cut/測試片_v1.srt` | 2 句")
    edit(d, "上傳 `測試片_v1.srt`", "上傳 `cut/測試片_v1.srt`")
    (d.parent / "cut").mkdir()
    shutil.move(str(d / "測試片_v1.srt"), str(d.parent / "cut" / "測試片_v1.srt"))
    expect("指名 cut/ 底下的 srt：在這支片自己的 cut/ 裡（應該通過）", d, [])
    d = build("srtcase")
    edit(d, "`測試片_v1.srt` | 2 句", "`測試片_v2.SRT` | 2 句")
    edit(d, "上傳 `測試片_v1.srt`", "上傳 `測試片_v2.SRT`")
    expect("指名 .SRT（大寫副檔名）但檔案不存在", d, ["srt 找得到"])


def srt_gaps(trial: Trial) -> None:
    """字幕檔漏行、多行台詞。"""
    build, edit, expect = trial.build, trial.edit, trial.expect
    d = build("srt13")
    (d / "測試片_v1.srt").write_text(
        "1\n00:00:01,000 --> 00:00:02,000\n第一句\n2\n最後一段同時漏了空行與時間碼\n",
        encoding="utf-8",
    )
    expect("srt 最後一段同時漏空行與時間碼（這支分不出來，列為已知限制）", d, [])
    d = build("srt14")
    (d / "測試片_v1.srt").write_text(
        "1\n00:00:01,000 --> 00:00:02,000\n第一行\n2\n第三行\n\n2\n00:00:03,000 --> 00:00:04,000\n第二段\n",
        encoding="utf-8",
    )
    expect("srt 多行台詞裡恰有一行等於下一段序號（應該通過）", d, [])
    d = build("srt15")
    (d / "測試片_v1.srt").write_text(
        "1\n00:00:01,000 --> 00:00:02,000\n第一句\n\n2\n", encoding="utf-8"
    )
    expect("srt 檔尾只剩一個孤伶伶的序號 2", d, ["srt 每一段"])
    d = build("srt11")
    (d / "測試片_v1.srt").write_text(
        "1\n00:00:01,000 --> 00:00:02,000\n第一句\n\n2\n最後一段漏了時間碼\n", encoding="utf-8"
    )
    expect("srt 最後一段漏了整行時間碼", d, ["srt 每一段"])
    d = build("srt12")
    (d / "測試片_v1.srt").write_text(
        "1\n00:00:01,000 --> 00:00:02,000\n第一行\n第二行\n3\n還是第一段的台詞\n\n2\n00:00:03,000 --> 00:00:04,000\n第二段\n",
        encoding="utf-8",
    )
    expect("srt 多行字幕、台詞裡有一行數字（應該通過）", d, [])
    d = build("srtsp")
    edit(d, "`測試片_v1.srt` | 2 句", "`新版 A/測試片_v1.srt` | 2 句")
    edit(d, "上傳 `測試片_v1.srt`", "上傳 `新版 A/測試片_v1.srt`")
    (d / "A").mkdir()
    shutil.copy(d / "測試片_v1.srt", d / "A" / "測試片_v1.srt")
    expect("指名「新版 A/」底下的 srt 不存在（A/ 與 youtube/ 有同名舊檔）", d, ["srt 找得到"])


def paths(trial: Trial) -> None:
    """路徑：指到別支片、別一集、不存在、編碼壞掉。"""
    build, edit, expect, tmp = trial.build, trial.edit, trial.expect, trial.tmp
    rc, res0 = check(tmp / "nope")
    good = rc == 2 and tally(res0)["通過"] == 0 and tally(res0)["沒檢查到"] == 1
    trial.note(good, f" 路徑不存在：回傳 {rc}、通過 {tally(res0)['通過']} 筆")
    # 指名的字幕用「..」指到別支片的檔：不能拿別支片的檔來判通過
    build("otherfilm")
    d = build("escape")
    (d / "測試片_v1.srt").unlink()
    edit(d, "`測試片_v1.srt` | 2 句", "`../../otherfilm/youtube/測試片_v1.srt` | 2 句")
    edit(d, "上傳 `測試片_v1.srt`", "上傳 `../../otherfilm/youtube/測試片_v1.srt`")
    expect("指名的 srt 用 .. 指到別支片的檔", d, ["srt 找得到"])
    # 同一個系列的兩集：路徑從系列資料夾寫起。指到自己這一集的可以；指到另一集的不行
    a_ = build("series/ep1")
    b_ = build("series/ep2")
    edit(a_, "`測試片_v1.srt` | 2 句", "`ep1/youtube/測試片_v1.srt` | 2 句")
    edit(a_, "上傳 `測試片_v1.srt`", "上傳 `ep1/youtube/測試片_v1.srt`")
    expect("系列片：路徑從系列資料夾寫起、指到自己這一集（應該通過）", a_, [])
    (b_ / "測試片_v1.srt").unlink()
    edit(b_, "`測試片_v1.srt` | 2 句", "`ep1/youtube/測試片_v1.srt` | 2 句")
    edit(b_, "上傳 `測試片_v1.srt`", "上傳 `ep1/youtube/測試片_v1.srt`")
    expect("系列片：第 2 集指名的是第 1 集的字幕", b_, ["srt 找得到"])
    # 字幕檔編碼壞掉（時間碼還在、台詞是壞位元組）：讀檔失敗要讓整次檢查回傳 2，不能當成正常
    d = build("srtenc")
    (d / "測試片_v1.srt").write_bytes(b"1\n00:00:01,000 --> 00:00:02,000\n\xff\xfe\xfa\xfb\n")
    try:
        check(d)
        good = False
    except UnicodeDecodeError:
        good = True
    trial.note(good, " 字幕檔不是合法的 UTF-8：檢查中止（主程式回傳 2）")
