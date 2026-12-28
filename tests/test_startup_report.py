"""開工套件：摘錄和報告。重點是沒列出來的一定要說，不能讓人以為沒有。"""

from __future__ import annotations

import contextlib
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SKILLS = Path(__file__).resolve().parents[1] / ".agents/skills"
sys.path[:0] = [str(SKILLS / "start-work/scripts"), str(SKILLS / "end-work/scripts")]

from startup import cli, flow, markdown, outline, progress, report, tasks  # noqa: E402 - 要先加路徑才找得到
from wrapup import chezmoi, settings  # noqa: E402 - 同上

HANDOFF = """# 交接單

- **最後更新時間**：2026-01-05（甲）

## 📎 仍要遵守的規定
- 不要動乙

## ✅ 已完成
- 做好登入
### 失敗的嘗試
- 舊的做法不行

## ❌ 失敗／待修
- **登出**會當掉，見 [紀錄](docs/a.md)
  - 只在手機
- 第二個

## ⏸️ 受阻／等外部條件
目前無。

## 🧪 未驗證
{unverified}

## 🎯 下一步
1. 先修登出
"""
COCKPIT = """# 駕駛艙

## ✅ 進度里程碑
- [x] **2026-01-01 (Win)**：舊的
- [x] **2026-01-09 (Win)**：最新的
- [x] **2026-01-03 (Win)**：中間的
- [ ] 還沒做的事

## 🧭 決策
- 用甲不用乙
"""


class ReportCase(unittest.TestCase):
    """用假專案和假的 Obsidian 庫跑整個開工。"""

    def setUp(self) -> None:
        """建立專案和駕駛艙。"""
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        tmp = Path(folder.name).resolve()
        self.root, self.vault = tmp / "proj", tmp / "vault"
        (self.vault / settings.NOTES).mkdir(parents=True)
        self.root.mkdir()
        self.write(
            "handoff.md", HANDOFF.format(unverified="\n".join(f"- 第{i}項" for i in range(9)))
        )
        self.write("ANTIGRAVITY.md", "規則\n" * 201)
        self.cockpit = self.vault / settings.NOTES / "proj-駕駛艙.md"
        self.cockpit.write_text(COCKPIT, encoding="utf-8", newline="\r\n")
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=self.root, check=True)
        for target, name, value in (
            (chezmoi, "installed", lambda: False),
            (settings, "find_vault", lambda: self.vault),
            (settings, "HOME", tmp),
        ):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def write(self, name: str, text: str) -> None:
        """寫一個專案裡的檔。"""
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def start(self, expected: int = 0) -> str:
        """跑一次開工，回傳印出來的字。"""
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(expected, cli.main([str(self.root)]))
        return out.getvalue()


class ReportTest(ReportCase):
    """印出來的報告。"""

    def test_open_items_are_separated(self) -> None:
        """失敗、受阻、未驗證分開；巢狀的舊失敗不混進來。"""
        said = self.start()
        failed = said.split("❌ 失敗／待修")[1].split("⏸")[0]
        self.assertIn("- 登出會當掉，見 紀錄\n    - 只在手機", failed)  # 待修的細節不能省
        self.assertIn("- 第二個", failed)
        self.assertNotIn("舊的做法", failed)
        self.assertIn("⏸ 受阻／等外部條件：無", said)
        self.assertIn("- 先修登出", said)
        self.assertIn("2026-01-05（甲）", said)

    def test_nothing_is_dropped_silently(self) -> None:
        """沒列完要說還有幾條和行號；其他段落和規定要指得到。"""
        said = self.start()
        lines = (self.root / "handoff.md").read_text(encoding="utf-8").split("\n")
        start = next(i for i, line in enumerate(lines, 1) if "🧪" in line)
        self.assertRegex(said, rf"還有 4 條，見 handoff\.md 第 {start}–\d+ 行")
        self.assertIn("仍要遵守的規定", said)
        self.assertIn("🧭 決策", said)

    def test_missing_section_is_not_reported_as_none(self) -> None:
        """交接單沒有那一段，不能說成「無」。"""
        self.write("handoff.md", "# 交接\n\n## 目標\n- 甲\n")
        said = self.start()
        self.assertIn("段落都認不出來，不代表沒有未結事項", said)
        self.assertIn("目標 3–", said)
        (self.root / "handoff.md").unlink()
        self.assertIn("沒有讀到 handoff.md", self.start())

    def test_cockpit_latest_by_date(self) -> None:
        """最近的進度照日期排，待辦另外計數。"""
        found = progress.read_cockpit(self.cockpit)
        self.assertEqual(["最新的", "中間的", "舊的"], [x.split("：")[1] for x in found.recent])
        self.assertEqual((4, 1), (found.count, found.unchecked))
        self.cockpit.unlink()
        self.assertIn("駕駛艙：用資料夾名稱", self.start())

    def test_long_files_are_flagged(self) -> None:
        """規則檔超過 200 行、交接單超過 1 萬字要提醒。"""
        self.write("handoff.md", HANDOFF.format(unverified="- " + "長" * 10_001))
        said = self.start()
        self.assertIn("ANTIGRAVITY.md 有 201 行", said)
        self.assertIn("超過 1 萬字", said)
        self.assertLess(len(said), 3_000)

    def test_blocked_by_doctor_still_shows_progress(self) -> None:
        """健檢沒過：結束碼是 2、阻擋寫在最前面，但還是看得到上次做到哪。"""
        self.write("scripts/workspace_doctor.py", "print('[阻擋] 壞了'); raise SystemExit(2)")
        said = self.start(expected=2)
        self.assertLess(said.index("[阻擋] 壞了"), said.index("【同步】"))
        self.assertIn("先修登出", said)

    def test_finished_items_show_the_latest(self) -> None:
        """舊的寫在上面、又分成兩段時，還是要拿最新的。"""
        old = "## ✅ 已完成\n- 2026-01-01 甲\n- 2026-01-02 乙\n- 2026-01-03 丙\n"
        self.write("handoff.md", old + "\n## ✅ 已完成（二）\n- 2026-01-09 丁\n")
        found = progress.read_handoff(self.root / "handoff.md")
        self.assertEqual(["丁", "丙", "乙"], [x[-1] for x in found.recent])
        said = self.start()
        self.assertIn("另外還有 1 條", said)
        self.assertIn("第 1–5、6–", said)

    def test_rules_are_never_shown_as_finished_work(self) -> None:
        """「已完成紀錄裡仍要遵守的事」是規定，要叫人去讀。"""
        text = "## ✅ 已完成\n- 甲\n\n## ✅ 已完成紀錄裡，仍要遵守的事\n- 不要動乙\n"
        self.write("handoff.md", text)
        said = self.start()
        self.assertIn("一定要讀：handoff.md 第 4–", said)
        self.assertNotIn("- 不要動乙", said)

    def test_text_before_the_first_section_is_shown(self) -> None:
        """目前狀態寫在最前面時，不能沒提到。"""
        self.write("handoff.md", "# 交接單\n更新：2026-02-02\n目前停在丙\n\n## 🎯 下一步\n- 丁\n")
        said = self.start()
        self.assertIn("最後更新：2026-02-02", said)
        self.assertIn("- 目前停在丙", said)

    def test_text_before_any_title_is_shown(self) -> None:
        """連大標題都沒有時，最前面寫的注意事項也要看得到。"""
        self.write("handoff.md", "注意：先不要部署\n\n## 🎯 下一步\n- 丁\n")
        self.assertIn("- 注意：先不要部署", self.start())

    def test_nested_sections_belong_to_only_one_side(self) -> None:
        """做完的底下有待修、待修的底下有做完，兩邊都不能混。"""
        text = "## ✅ 已完成\n- 甲\n\n### ❌ 失敗／待修\n- 乙壞掉\n\n### 其他紀錄\n- 丙\n"
        self.write("handoff.md", text)
        found = progress.read_handoff(self.root / "handoff.md")
        self.assertEqual(["甲", "### 其他紀錄", "丙"], found.done[0].entries)
        self.assertEqual(["乙壞掉"], found.opened["❌ 失敗／待修"][0].entries)
        self.write("handoff.md", "## ❌ 失敗／待修\n- 丁壞掉\n\n### ✅ 已完成\n- 戊修好\n")
        found = progress.read_handoff(self.root / "handoff.md")
        self.assertEqual(["丁壞掉"], found.opened["❌ 失敗／待修"][0].entries)
        self.assertEqual(["戊修好"], found.recent)

    def test_cockpit_with_another_name(self) -> None:
        """駕駛艙的名字和資料夾不同時，照規則檔寫的名字找。"""
        self.cockpit.rename(self.cockpit.with_name("別的名字-駕駛艙.md"))
        self.write("ANTIGRAVITY.md", "駕駛艙：`01-專案與主題 (Projects)/別的名字-駕駛艙.md`\n")
        self.assertIn("別的名字-駕駛艙.md", self.start())

    def test_cockpit_without_a_known_section(self) -> None:
        """沒認出進度段，不能說成 0 條。"""
        self.cockpit.write_text("# 駕駛艙\n## 近況\n- 甲\n", encoding="utf-8")
        said = self.start()
        self.assertIn("沒認出進度段", said)
        self.assertNotIn("共 0 條", said)

    def test_unusable_folder_shows_only_the_block(self) -> None:
        """.git 壞掉時不讀交接單，免得照著舊的內容做。"""
        (self.root / ".git/HEAD").unlink()
        said = self.start(expected=2)
        self.assertIn("讀不懂", said)
        self.assertNotIn("先修登出", said)

    def test_crossed_out_items_are_counted_not_listed(self) -> None:
        """劃掉的不列，但要說有幾條。"""
        items = (
            "- ~~修好了~~：昨天\n- [x] 也好了\n- [ ] 還沒修\n"
            "- ~~登入~~ 只修了 Windows\n- ~~舊的~~：全部修好（細節還在別處）\n"
        )
        self.write("handoff.md", f"## ❌ 失敗／待修\n{items}")
        said = self.start()
        self.assertNotIn("修好了", said)
        self.assertNotIn("也好了", said)
        self.assertIn("還沒修", said)
        self.assertIn("只修了 Windows", said)
        self.assertIn("另有 3 條已經劃掉或打勾", said)

    def test_task_cards(self) -> None:
        """任務單沒查成，不能當成沒有任務單。"""
        self.assertEqual([], tasks.listing(self.root))
        self.write("docs/agent-tasks/README.md", "x")
        script = "scripts/check_scope.py"
        self.write(script, "print('[任務單] open｜t1')")
        self.assertEqual(["[任務單] open｜t1"], tasks.listing(self.root))
        self.write(script, "print('[不合格] 重疊'); raise SystemExit(1)")
        self.assertIn("範圍重疊", tasks.listing(self.root)[0])
        self.write(script, "print('[環境錯誤] 格式'); raise SystemExit(2)")
        self.assertIn("不能當成沒有任務單", tasks.listing(self.root)[0])
        self.write(script, "raise ValueError('當掉也是結束碼 1')")
        self.assertIn("不能當成沒有任務單", tasks.listing(self.root)[0])
        (self.root / script).unlink()
        with mock.patch.object(tasks, "SHARED", self.root / "沒有"):
            self.assertIn("不能當成沒有任務單", tasks.listing(self.root)[0])


class BulkheadTest(ReportCase):
    """一段壞了只少那一段；但決定能不能動檔案的檢查壞了，要擋下來。"""

    def test_unreadable_cockpit_only_loses_the_cockpit(self) -> None:
        """駕駛艙讀不到（例如雲端檔還沒下載），其他照印。"""
        self.cockpit.write_bytes(b"\xff\xfe\x00")
        said = self.start()
        self.assertIn("「駕駛艙」沒有讀成，其他照常", said)
        self.assertIn("駕駛艙：有找到但沒讀成", said)
        self.assertNotIn("都找不到", said)
        self.assertIn("先修登出", said)

    def test_any_reader_can_break_alone(self) -> None:
        """每一段各壞一次，剩下的都還在。"""
        for module, name, title in (
            (flow.tasks, "listing", "任務單"),
            (flow.progress, "read_handoff", "交接單"),
            (flow.progress, "read_cockpit", "駕駛艙"),
            (flow.blueprint, "read", "規則檔"),
            (flow.shared, "look", "dotfiles"),
            (flow.locate, "obsidian", "Obsidian 庫"),
        ):
            with self.subTest(title), mock.patch.object(module, name, side_effect=KeyError("壞")):
                said = self.start()
                self.assertIn(f"「{title}」沒有讀成", said)
                self.assertIn("【動手前要讀】", said)

    def test_a_broken_task_card_does_not_hide_the_others(self) -> None:
        """有一張任務單壞掉，其他的還是要全部列出來。"""
        (self.root / "docs/agent-tasks").mkdir(parents=True)
        lines = [f"[任務單] {n}" for n in range(9)] + ["一般說明"] * 9
        with mock.patch.object(flow.tasks, "run_python", return_value=(2, "\n".join(lines))):
            said = self.start()
        for number in range(9):
            self.assertIn(f"[任務單] {number}", said)
        self.assertIn("另有 3 行沒列", said)

    def test_a_part_of_the_report_can_break_alone(self) -> None:
        """排版壞了一段，也說得出來。"""
        with mock.patch.dict(report.PARTS, {"還沒結束的事": mock.Mock(side_effect=KeyError("壞"))}):
            said = self.start()
        self.assertIn("「還沒結束的事」沒有讀成", said)
        self.assertIn("最新的", said)

    def test_a_broken_health_check_blocks(self) -> None:
        """健檢自己壞了，不能當成健康，也不能去更新。"""
        with mock.patch.object(flow.health, "check", side_effect=KeyError("壞")):
            with mock.patch.object(flow.sync, "update") as update:
                said = self.start(expected=2)
        self.assertIn("[阻擋] 「健檢」沒有讀成", said)
        self.assertFalse(update.call_args.args[1])


class FarRepoTest(ReportCase):
    """專案落後遠端時，整個流程的先後順序。"""

    def setUp(self) -> None:
        """遠端多一個提交，內容是新的交接單。"""
        super().setUp()
        far = self.root.parent / "far.git"
        for words in (
            ("config", "user.name", "t"),
            ("config", "user.email", "t@example.com"),
            ("add", "-A"),
            ("commit", "-qm", "一"),
            ("clone", "-q", "--bare", ".", str(far)),
            ("remote", "add", "origin", str(far)),
            ("fetch", "-q"),
            ("branch", "-q", "--set-upstream-to=origin/main"),
        ):
            self.git(*words)
        self.write("handoff.md", "## 🎯 下一步\n- 遠端的新內容\n")
        self.git("commit", "-qam", "二")
        self.git("push", "-q")
        self.git("reset", "-q", "--hard", "HEAD~1")

    def git(self, *words: str) -> str:
        """在專案裡跑 git。"""
        done = subprocess.run(["git", *words], cwd=self.root, check=True, capture_output=True)
        return done.stdout.decode().strip()

    def test_the_handoff_is_read_after_updating(self) -> None:
        """先更新再讀，讀到的才是新的。"""
        self.assertIn("遠端的新內容", self.start())

    def test_a_block_stops_the_update(self) -> None:
        """有阻擋就不更新，專案和 Obsidian 庫都一樣。"""
        before = self.git("rev-parse", "HEAD")
        blocked = flow.health.Health(blocks=["壞了"])
        with mock.patch.object(flow.health, "check", return_value=blocked):
            said = self.start(expected=2)
        self.assertEqual(before, self.git("rev-parse", "HEAD"))
        self.assertIn("這次沒有自動更新", said)


class MarkdownTest(unittest.TestCase):
    """切段落。"""

    def read(self, text: str) -> list[markdown.Section]:
        """把文字存成檔再讀。"""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "a.md"
            path.write_text(text, encoding="utf-8")
            return markdown.read(path)

    def test_code_block_headings_are_ignored(self) -> None:
        """程式碼區塊裡的 # 不是標題。"""
        found = self.read("## 甲\n```\n## 不是標題\n```\n## 乙\n- x\n")
        self.assertEqual(["甲", "乙"], [s.title for s in found])

    def test_tables_and_paragraphs_count(self) -> None:
        """表格和一般段落也算內容。"""
        (section,) = self.read("## 甲\n| a | b |\n| :-- | --- |\n| 1 | 2 |\n一段話\n---\n")
        self.assertEqual(["| a | b |", "| 1 | 2 |", "一段話"], section.entries)

    def test_a_format_hint_is_not_an_open_item(self) -> None:
        """範本留著的「無（若有，必寫…）」是格式說明，不是一件事。"""
        section = self.read("## 甲\n- 無（若有，必寫明等誰）\n- 等老師回信\n")[0]
        self.assertEqual(["等老師回信"], [x.lstrip("- ") for x in section.active])

    def test_empty_only_when_it_says_none(self) -> None:
        """只有「無」才算沒有；後面有說明就要列出來。"""
        for text, empty in {
            "- 無。": True,
            "（目前沒有）": True,
            "": True,
            "- 無法登入": False,
            "- 目前沒有網路時會當掉": False,
            "- 無\n  但還有一件": False,
        }.items():
            with self.subTest(text):
                self.assertEqual(empty, self.read(f"## 甲\n{text}\n")[0].empty)

    def test_a_ticked_item_with_open_parts_is_not_finished(self) -> None:
        """自己打勾、底下還有沒打勾的，要算還沒做完。"""
        self.assertFalse(markdown.is_finished("[x] 父項\n  - [ ] 子項還沒修"))
        self.assertTrue(markdown.is_finished("[x] 父項\n  - [x] 子項"))

    def test_one_line_fence_does_not_hide_the_rest(self) -> None:
        """同一行就關起來的 ``` 不是區塊，後面的標題還要看得到。"""
        found = self.read("# 書\n```指令```\n## 甲\n- x\n")
        self.assertEqual(["書", "甲"], [s.title for s in found])


class OutlineTest(unittest.TestCase):
    """認段落。"""

    def test_kinds(self) -> None:
        """標題有好幾種字時，不能認錯。"""
        for title, kind in {
            "❌ 失敗／待修": "❌ 失敗／待修",
            "待修": "❌ 失敗／待修",
            "上次失敗的嘗試（不要再試）": outline.RULES,
            "❌ 不要做的事": outline.RULES,
            "下一步（失敗時改走 B）": "🎯 下一步",
            "✅ 已完成紀錄裡，仍要遵守的事": outline.RULES,
            "✅ 已完成": outline.DONE,
            "✅ 已完成（原 ❌ 失敗項）": outline.DONE,
            "未完成事項": "❌ 失敗／待修",
            "❌ 失敗／待修（含嘗試過的修法）": "❌ 失敗／待修",
            "🎯 下一步（嘗試 B 方案）": "🎯 下一步",
            "背景": "",
        }.items():
            with self.subTest(title):
                self.assertEqual(kind, outline.kind_of(title)[0])


if __name__ == "__main__":
    unittest.main()
