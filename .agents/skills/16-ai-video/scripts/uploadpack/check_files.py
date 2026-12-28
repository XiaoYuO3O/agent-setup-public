"""檢查封面圖和字幕檔。"""

from __future__ import annotations

from pathlib import Path

from .pack import Pack
from .pictures import cover_candidates, distinct_images
from .refs import SRT_REF, file_refs, has_path, resolve
from .srt import check_srt


def covers(pack: Pack) -> None:
    """封面。"""
    from PIL import Image  # 沒裝時 check() 已經先停下來說明

    add = pack.add
    d = pack.folder
    cover = d / "cover.png"
    if cover.is_file():
        try:
            w, h = Image.open(cover).size
            add((w, h) == (1280, 720), "cover.png 是 1280x720", f"{w}x{h}")
        except Exception as e:  # noqa: BLE001
            add(False, "cover.png 讀得了", f"{type(e).__name__}")
    else:
        add(
            False,
            "有 cover.png（使用者選定的那一張）",
            "還沒選就先放推薦的，metadata 註明「使用者還沒選」",
        )
    cands, broken = cover_candidates(d)  # broken：連檔頭都讀不了的
    for p in list(cands):  # 檔頭讀得到、像素資料壞掉的圖：也列為不通過，不讓程式中斷
        try:
            Image.open(p).convert("L").resize((32, 18)).tobytes()
        except Exception:  # noqa: BLE001
            broken.append(p.name)
            cands.remove(p)
    if broken:
        add(False, "封面圖檔都讀得了", "壞掉的：" + "、".join(broken))
    n = distinct_images(cands)
    add(
        n >= 3,
        "可上傳的封面有 3 張不一樣的",
        f"候選 {len(cands)} 個檔（剛好 16:9 的），看起來不一樣的 {n} 張（總覽圖、同一張存兩份都不算）",
    )


def subtitles(pack: Pack) -> None:
    """字幕：metadata 指名的 srt 要找得到。有寫路徑的照路徑找（不讓 youtube/ 裡的同名舊檔頂替）；只有檔名的在 youtube/ 找。"""
    add = pack.add
    text = pack.text
    d = pack.folder
    refs = file_refs(text, SRT_REF)
    found = {}
    for ref in refs:
        found[ref] = resolve(d, ref)
    ok_names = {Path(r).name for r, p in found.items() if p is not None and has_path(r)}
    # 只寫檔名的那一種，如果同一個檔名在別處寫了完整路徑而且找得到，就是同一個檔
    missing = [r for r, p in found.items() if p is None and not (not has_path(r) and r in ok_names)]
    srts = sorted({p for p in found.values() if p})
    if not refs:
        # metadata 完全沒提到 srt 時，才看 youtube/ 裡有什麼；一樣要真的在這支片的資料夾裡（連到別一集的捷徑不算）
        srts = sorted(
            p
            for p in d.glob("*.srt")
            if p.is_file() and p.resolve().is_relative_to(d.parent.resolve())
        )  # is_file：名字叫 x.srt 的資料夾、斷掉的連結不算
    if missing:
        add(False, "metadata 指名的 srt 找得到", "找不到：" + "、".join(missing[:3]))
    if not srts and not missing:
        add(False, "有 srt 字幕", "youtube/ 裡沒有，metadata 也沒有指到別處的 srt")
    for p in srts:
        good, bad = check_srt(p)
        add(
            good >= 1 and bad == 0,
            f"srt 每一段都有完整的起訖時間與台詞：{p.name}",
            f"{good} 段正常、{bad} 段有問題",
        )
