"""文件地圖的檢查：漏登記、壞連結、登記兩次、走不到都要擋；卡片只有標題、主題、路徑、連結。"""

from __future__ import annotations

import contextlib
import io
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "templates" / "project-starter" / "scripts"  # 正本只在設定專案裡有
SCRIPTS = TEMPLATE if (TEMPLATE / "docmap").is_dir() else ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

from docmap import checks, cli, config, draft, topics, vault  # noqa: E402 - 要先加路徑

GOOD = """# 地圖
## 甲
- **連到**：乙

| 文件 | 看什麼 | 順序 |
| :-- | :-- | :-- |
| [交接單](../handoff.md) | 現在 | 先看 |
| [地圖](./MAP.md) | 這份 | 再看 |

## 乙
- **連到**：甲

| 文件 | 看什麼 | 順序 |
| :-- | :-- | :-- |
| [說明](<./a (上).md>) | 內容 | 先看 |
"""
FILES = ["docs/MAP.md", "docs/a (上).md", "handoff.md"]


class DocMapCase(unittest.TestCase):
    """每個測試都用一個全新的假專案。"""

    def setUp(self) -> None:
        self.root = self.folder()
        self.cfg = config.Config(
            name="試",
            github="https://github.com/o/r/blob/main/",
            local="C:/Users/USER/Projects/試/",
            cockpit="試-駕駛艙",
            outside={"別的": "別的-駕駛艙"},
        )
        self.write("docs/MAP.md", GOOD)
        self.write("handoff.md", "[地圖](./docs/MAP.md)\n")
        self.write("docs/a (上).md", "不能外流的內文 [回去](../handoff.md)\n")

    def folder(self) -> Path:
        path = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, path, ignore_errors=True)
        return path

    def write(self, name: str, text: str) -> None:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))

    def read(self, name: str) -> str:
        return (self.root / name).read_text(encoding="utf-8")

    def check(self, *more: str) -> list[str]:
        return checks.check(self.root, self.cfg, [*FILES, *more])


class CheckTest(DocMapCase):
    def test_a_complete_map_passes(self) -> None:
        self.assertEqual(self.check(), [])
        steps = checks.steps_from(self.root, self.cfg, FILES)
        self.assertEqual(steps, {"handoff.md": 0, "docs/MAP.md": 1, "docs/a (上).md": 2})

    def test_an_unregistered_document_fails(self) -> None:
        self.write("docs/new.md", "新的\n")
        self.assertIn("沒登記：docs/new.md", "\n".join(self.check("docs/new.md")))

    def test_a_broken_link_fails_but_code_does_not_count(self) -> None:
        fenced = "```\n[x](./gone1.md)\n```\n"
        self.write("docs/a (上).md", fenced + "`[x](./gone2.md)` [x](./gone3.md)\n")
        self.assertEqual(self.check(), ["壞連結：docs/a (上).md → ./gone3.md"])
        self.cfg.known_broken = [["docs/a (上).md", "./gone3.md"]]
        self.assertEqual(self.check(), [])

    def test_links_inside_any_code_block_do_not_count(self) -> None:
        blocks = "- 例\n  ```\n  [a](nope.md)\n  ```\n~~~\n[b](nope2.md)\n~~~\n[c](gone.md)\n"
        self.write("handoff.md", "[地圖](./docs/MAP.md)\n" + blocks)
        self.assertEqual(self.check(), ["壞連結：handoff.md → gone.md"])

    def test_a_document_registered_twice_fails(self) -> None:
        again = "| [說明二](<./a (上).md>) | 又一次 | 舊 |\n"
        self.write("docs/MAP.md", GOOD + again)
        self.assertIn("登記了 2 次：docs/a (上).md", self.check())

    def test_a_document_too_far_away_fails(self) -> None:
        self.write("handoff.md", "沒有連結\n")
        self.assertEqual(sum("走不到" in x for x in self.check()), 2)

    def test_history_is_not_a_road(self) -> None:
        self.write("handoff.md", "[舊的](./handoff-歷史.md)\n")
        self.write("handoff-歷史.md", "[地圖](./docs/MAP.md)\n")
        self.assertIn("走不到：docs/MAP.md", "\n".join(self.check("handoff-歷史.md")))

    def test_wrong_topic_order_and_blank_description_fail(self) -> None:
        text = GOOD.replace("**連到**：乙", "**連到**：丙")
        self.write("docs/MAP.md", text.replace("| 內容 | 先看 |", "| （待寫） | 隨便 |"))
        bad = "\n".join(self.check())
        for part in ("不存在的主題：丙", "順序要寫", "還沒寫看什麼"):
            self.assertIn(part, bad)

    def test_wikilinks_are_followed(self) -> None:
        self.write("handoff.md", "[[MAP|地圖]]\n")
        self.assertEqual(self.check(), [])

    def test_excluded_folders_are_never_looked_up(self) -> None:
        self.write("docs/a (上).md", "[x](../data/secret/list.md)\n")
        asked, real = [], Path.exists

        def spy(path: Path, **options: bool) -> bool:
            asked.append(path.as_posix())
            return real(path, **options)

        with mock.patch.object(Path, "exists", spy):
            self.assertEqual(self.check(), [])
        self.assertFalse([x for x in asked if "/data/" in x])

    def test_stale_paths_are_reported(self) -> None:
        paths = "`specs/MAP.md` `docs/MAP.md` `docs/沒這份.md` `grep x specs/MAP.md`"
        self.write("handoff.md", f"[地圖](./docs/MAP.md) {paths}\n")
        found = checks.stale(self.root, self.cfg, FILES)
        self.assertEqual(found, ["handoff.md 寫 specs/MAP.md，現在在 docs/MAP.md"])


class DraftTest(DocMapCase):
    def test_draft_rows_can_be_pasted_back(self) -> None:
        name = "docs/b [二] #1.md"
        self.write(name, "# 第二份 | 標題\n")
        with mock.patch.object(draft, "list_docs", lambda *_: [*FILES, name]):
            text = draft.draft(self.root, self.cfg)
        row = next(x for x in text.split("\n") if x.startswith("| ["))
        self.write("docs/MAP.md", GOOD + row.replace(topics.TODO, "") + "\n")
        self.assertEqual(self.check(name), [])


class VaultCase(DocMapCase):
    """多一個假的 Obsidian 庫。"""

    def setUp(self) -> None:
        super().setUp()
        self.vault = self.folder()
        self.notes = self.vault / config.NOTES
        self.notes.mkdir(parents=True)
        for note in (self.cfg.cockpit, *self.cfg.outside.values()):
            link = f"[[{self.cfg.folder}/{topics.TOP}|文件地圖]]"
            (self.notes / f"{note}.md").write_text(link, encoding="utf-8")
        self.cards = self.vault / self.cfg.folder
        vault.write_picture(self.vault, self.cfg, b"<svg/>")

    def write_cards(self) -> tuple[int, int]:
        return vault.write_cards(self.vault, self.root, self.cfg)

    def check_cards(self) -> list[str]:
        return vault.check_cards(self.vault, self.root, self.cfg)


class CardTest(VaultCase):
    def test_cards_carry_no_document_text(self) -> None:
        self.assertEqual(self.write_cards(), (6, 6))  # 首頁 1、主題 2、文件 3
        self.assertEqual(self.check_cards(), [])
        have = vault.written(self.cards)
        self.assertFalse([name for name, text in have.items() if "不能外流" in text])
        self.assertIn("file:///C:/Users/USER/Projects/%E8%A9%A6/docs/a%20%28", have["說明"])
        self.assertIn("/blob/main/docs/a%20%28", have["說明"])

    def test_unchanged_cards_are_not_written_again(self) -> None:
        self.write_cards()
        self.assertEqual(self.write_cards(), (6, 0))

    def test_edited_cards_are_found_and_my_notes_are_kept(self) -> None:
        self.write_cards()
        mine, card = self.cards / "我自己的筆記.md", self.cards / "說明.md"
        mine.write_text("手寫", encoding="utf-8")
        card.write_text(card.read_text(encoding="utf-8") + "多寫一句內文\n", encoding="utf-8")
        bad = "\n".join(self.check_cards())
        self.assertIn("不是最新：說明", bad)
        self.assertIn("以外的內容：說明", bad)
        self.write_cards()
        self.assertEqual(mine.read_text(encoding="utf-8"), "手寫")
        self.assertEqual(self.check_cards(), [])

    def test_a_handwritten_note_with_the_same_name_is_not_overwritten(self) -> None:
        (self.cards / "說明.md").write_text("手寫", encoding="utf-8")
        with self.assertRaises(SystemExit):
            self.write_cards()
        self.assertEqual((self.cards / "說明.md").read_text(encoding="utf-8"), "手寫")

    def test_renaming_only_the_case_replaces_the_card(self) -> None:
        self.write("docs/MAP.md", GOOD.replace("[說明]", "[readme]"))
        self.write_cards()
        self.write("docs/MAP.md", GOOD.replace("[說明]", "[README]"))
        self.write_cards()
        self.assertIn("README", vault.written(self.cards))
        self.assertNotIn("readme", vault.written(self.cards))

    def test_the_cockpit_must_link_to_the_map(self) -> None:
        self.write_cards()
        (self.notes / f"{self.cfg.cockpit}.md").write_text("沒有連結", encoding="utf-8")
        self.assertIn("駕駛艙沒有連到地圖", "\n".join(self.check_cards()))


class CliTest(VaultCase):
    """整支程式一起跑：一個部分壞了，其他部分照做，但要說出來。"""

    def setUp(self) -> None:
        super().setUp()
        text = (
            '{"name": "試", "github": "https://github.com/o/r/blob/main/",'
            ' "local": "C:/Users/USER/Projects/試/", "cockpit": "試-駕駛艙",'
            ' "outside": {"別的": "別的-駕駛艙"}}'
        )
        self.write(config.CONFIG, text)
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)

    def run_cli(self, *args: str) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.main([*args, "--vault", str(self.vault)], self.root)
        return code, out.getvalue()

    def test_cards_and_picture_are_written(self) -> None:
        code, text = self.run_cli("--cards")
        self.assertEqual(code, 0, text)
        self.assertTrue(self.read("docs/MAP.svg").startswith("<svg"))
        self.assertEqual(self.run_cli("--check-cards")[0], 0)

    def test_a_broken_picture_does_not_stop_the_cards(self) -> None:
        with mock.patch.object(cli, "picture", side_effect=ValueError("畫壞了")):
            code, text = self.run_cli("--cards")
        self.assertEqual(code, 1)
        self.assertIn("畫壞了", text)
        self.assertEqual(len(vault.written(self.cards)), 6)

    def test_a_picture_that_cannot_be_opened_keeps_the_old_one(self) -> None:
        self.run_cli("--cards")
        before = self.read("docs/MAP.svg")
        with mock.patch.object(cli, "picture", return_value="<svg>壞 & 掉</svg>"):
            self.assertEqual(self.run_cli("--cards")[0], 1)
        self.assertEqual(self.read("docs/MAP.svg"), before)

    def test_special_letters_and_a_different_case_folder(self) -> None:
        text = self.read(config.CONFIG).replace('"name": "試"', '"name": "R&D"')
        self.write(config.CONFIG, "\ufeff" + text)  # PowerShell 存檔會帶 BOM
        self.write("Data/secret.md", "不該列的\n")
        (self.notes / "R&D-地圖").mkdir()
        link = "[[01-專案與主題 (Projects)/R&D-地圖/00 文件地圖]]"
        (self.notes / f"{self.cfg.cockpit}.md").write_text(link, encoding="utf-8")
        code, said = self.run_cli("--cards")
        self.assertEqual(code, 0, said)

    def test_a_broken_vault_does_not_hide_a_good_map(self) -> None:
        with mock.patch.object(cli.vault, "write_cards", side_effect=PermissionError("鎖住")):
            code, text = self.run_cli("--cards")
        self.assertEqual(code, 1)
        self.assertIn("文件地圖：PASS", text)
        self.assertIn("地圖本身沒問題", text)

    def test_a_bad_map_stops_before_the_vault(self) -> None:
        self.write("docs/new.md", "沒登記\n")
        self.assertEqual(self.run_cli("--cards")[0], 1)
        self.assertEqual(vault.written(self.cards), {})


class ConfigTest(DocMapCase):
    def test_github_address_can_come_from_git(self) -> None:
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        subprocess.run(["git", "remote", "add", "origin", "x"], cwd=self.root, check=True)
        self.cfg.github = "origin/main"
        for url in (
            "https://github.com/me/x.y.git",
            "git" + "@github.com:me/x.y.git",  # 拆開寫，才不會被當成有人的信箱
            "https://github.com/me/x.y",
        ):
            command = ["git", "remote", "set-url", "origin", url]
            subprocess.run(command, cwd=self.root, check=True)
            want = "https://github.com/me/x.y/blob/main/"
            self.assertEqual(config.web(self.root, self.cfg), want)


class ThisProjectTest(unittest.TestCase):
    @unittest.skipUnless((ROOT / config.CONFIG).is_file(), "這裡沒有自己的文件地圖")
    def test_the_real_map_is_complete(self) -> None:
        self.assertEqual(checks.check(ROOT, config.load(ROOT)), [])

    @unittest.skipUnless(TEMPLATE.is_dir() and (ROOT / "scripts/docmap").is_dir(), "不是設定專案")
    def test_this_project_uses_the_same_version_as_the_template(self) -> None:
        names = ["doc_map.py", *(f"docmap/{p.name}" for p in (TEMPLATE / "docmap").glob("*.py"))]
        for name in names:
            want = (TEMPLATE / name).read_text(encoding="utf-8")
            have = (ROOT / "scripts" / name).read_text(encoding="utf-8")
            self.assertEqual(have, want, name)


if __name__ == "__main__":
    unittest.main()
