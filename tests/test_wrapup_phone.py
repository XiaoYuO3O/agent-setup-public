"""收工套件：卡片單向複製到 iPhone，Google 雲端那邊一個位元組都不能動。"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / ".agents/skills/end-work/scripts"
sys.path.insert(0, str(SCRIPTS))

from wrapup import phone  # noqa: E402 - 要先加路徑才找得到
from wrapup.errors import StopError  # noqa: E402 - 同上
from wrapup.settings import NOTES  # noqa: E402 - 同上

HEAD = "<!-- doc_map.py 產生，手改會被蓋掉 -->\n"
FOLDER = f"{NOTES}/甲-地圖"


def snapshot(root: Path) -> dict[str, tuple[bytes, int]]:
    """每個檔的內容和修改時間。"""
    files = (path for path in root.rglob("*") if path.is_file())
    return {p.relative_to(root).as_posix(): (p.read_bytes(), p.stat().st_mtime_ns) for p in files}


class PhoneTest(unittest.TestCase):
    """用假的 Google 雲端和假的 iCloud 資料夾。"""

    def setUp(self) -> None:
        """建立兩邊的資料夾。"""
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        base = Path(folder.name)
        self.google, self.icloud, self.state = base / "google", base / "icloud", base / "state"
        self.cards = self.google / FOLDER
        self.cards.mkdir(parents=True)
        self.icloud.mkdir()
        for name in ("00 文件地圖", "a", "b"):
            (self.cards / f"{name}.md").write_text(HEAD + name, encoding="utf-8")
        (self.cards / "全貌圖.svg").write_text("<svg/>", encoding="utf-8")
        (self.cards / "手寫.md").write_text("我的筆記", encoding="utf-8")
        (self.google / NOTES / "甲-駕駛艙.md").write_text("私人筆記", encoding="utf-8")

    def copy(self) -> phone.Plan:
        """真的複製一次。"""
        return phone.copy(self.google, self.icloud, self.state)

    def test_plan_writes_nothing(self) -> None:
        """預覽不寫檔。"""
        plan = phone.make_plan(self.google, self.icloud, self.state)
        self.assertEqual(5, len(plan.write))
        self.assertFalse(snapshot(self.icloud) or self.state.exists())

    def test_only_cards_go_out_and_source_is_untouched(self) -> None:
        """只複製卡片，來源不變，重跑不重寫。"""
        before = snapshot(self.google)
        plan = self.copy()
        names = {Path(name).name for name in snapshot(self.icloud)}
        self.assertEqual({phone.HOME_PAGE, "00 文件地圖.md", "a.md", "b.md", "全貌圖.svg"}, names)
        self.assertEqual([f"{FOLDER}/手寫.md"], plan.skipped)
        self.assertEqual(before, snapshot(self.google))
        self.assertEqual([], self.copy().write)

    def test_phone_edits_are_kept_and_never_reach_the_source(self) -> None:
        """手機改過的先留一份，再換回正確的，來源不變。"""
        self.copy()
        before = snapshot(self.google)
        (self.icloud / FOLDER / "a.md").write_text("手機亂改", encoding="utf-8")
        self.assertEqual([f"{FOLDER}/a.md"], self.copy().edited_on_phone)
        kept = [p.read_text(encoding="utf-8") for p in (self.state / "換下來的").rglob("a.md")]
        self.assertEqual(["手機亂改"], kept)
        fixed = (self.icloud / FOLDER / "a.md").read_text(encoding="utf-8")
        self.assertEqual(HEAD + "a", fixed)
        self.assertEqual(before, snapshot(self.google))

    def test_removed_card_is_set_aside_and_extra_files_stay(self) -> None:
        """來源刪掉的先留一份；手機自己新增的不動。"""
        self.copy()
        (self.icloud / "手機自己寫的.md").write_text("x", encoding="utf-8")
        (self.cards / "b.md").unlink()
        plan = self.copy()
        self.assertEqual([f"{FOLDER}/b.md"], plan.removed)
        self.assertEqual(["手機自己寫的.md"], plan.extra_on_phone)
        self.assertFalse((self.icloud / FOLDER / "b.md").exists())
        self.assertTrue((self.icloud / "手機自己寫的.md").exists())
        self.assertTrue(list((self.state / "換下來的").rglob("b.md")))

    def test_stops_when_source_vanishes(self) -> None:
        """來源突然少很多，或雲端沒開，就什麼都不做。"""
        for i in range(60):
            (self.cards / f"n{i}.md").write_text(HEAD, encoding="utf-8")
        self.copy()
        before = snapshot(self.icloud)
        for i in range(40):
            (self.cards / f"n{i}.md").unlink()
        with self.assertRaises(StopError):
            self.copy()
        with self.assertRaises(StopError):
            phone.copy(self.google / "沒掛上", self.icloud, self.state)
        self.assertEqual(before, snapshot(self.icloud))

    def test_refuses_overlap_and_missing_phone_vault(self) -> None:
        """兩邊沒隔開，或手機的庫還沒建，都停。"""
        inside = self.google / "手機"
        inside.mkdir()
        for bad in (self.google, inside, self.google.parent, self.icloud / "沒有"):
            with self.subTest(bad), self.assertRaises(StopError):
                phone.copy(self.google, bad, self.state)


if __name__ == "__main__":
    unittest.main()
