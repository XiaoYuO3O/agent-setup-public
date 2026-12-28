"""自我測試用的工具：做假的上架包、改壞它、比對結果。"""

from __future__ import annotations

from pathlib import Path

from .check import check
from .samples import GOOD_MD, GOOD_SRT


class Trial:
    """一次自我測試。

    Attributes:
        tmp: 放假上架包的暫存資料夾。
        ok: 到目前為止是不是全部符合預期。
    """

    def __init__(self, tmp: Path) -> None:
        self.tmp, self.ok = tmp, True

    def note(self, good, message):
        """記一筆並印出來。"""
        self.ok &= bool(good)
        print(("  OK  " if good else "  FAIL") + message)

    def build(self, name):
        """做一個全部都對的上架包，回傳資料夾。"""
        from PIL import Image, ImageDraw  # 沒裝時 selftest() 已經先停下來說明

        d = (
            self.tmp / "短片" / name / "youtube"
        )  # 跟專案一樣放在「短片/<片>/youtube」，往上找檔只會找到這支片的資料夾為止
        d.mkdir(parents=True)
        (d / "metadata.md").write_text(GOOD_MD, encoding="utf-8")
        (d / "測試片_v1.srt").write_text(GOOD_SRT, encoding="utf-8")
        (d / "說明欄_含免責聲明.txt").write_text(
            "這是說明欄全文。\n本片為 AI 生成內容。配樂：MiniMax-Music3。\n", encoding="utf-8"
        )
        for i, col in enumerate(((200, 40, 40), (40, 160, 60), (40, 60, 200))):
            im = Image.new("RGB", (1280, 720), col)
            ImageDraw.Draw(im).rectangle(
                [100 + 300 * i, 100, 500 + 300 * i, 600], fill=(255, 255, 255)
            )
            im.save(d / f"cover_{'ABC'[i]}.jpg")
            if i == 1:
                im.save(d / "cover.png")
        return d

    def edit(self, d, a, b, n=1):
        """改 metadata.md 的一段字；找到的次數不對就停。"""
        p = d / "metadata.md"
        t = p.read_text(encoding="utf-8")
        assert t.count(a) == n, (a, t.count(a))
        p.write_text(t.replace(a, b), encoding="utf-8")

    def expect(self, label, d, want_bad):
        """want_bad：應該出現在「不通過」項目名稱裡的關鍵字清單；空清單＝應該 0 不通過。"""
        rc, res = check(d)
        bad = [r[1] for r in res if r[0] == "不通過"]
        good = (not want_bad and not bad and rc == 0) or (
            want_bad and rc == 1 and all(any(k in b for b in bad) for k in want_bad)
        )
        self.note(
            good,
            f" {label}：不通過 {len(bad)} 項" + ("" if good else f" → {bad}（應含 {want_bad}）"),
        )
