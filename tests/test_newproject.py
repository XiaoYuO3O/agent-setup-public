"""建新專案：預覽不動檔、已經有的不覆蓋、附加的壞了其他照做、上傳前一定確認是私有。"""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

from newproject_case import NAME, SECRET, NewProjectCase, git  # noqa: E402 - 要先加路徑

# isort: split
from newproject import cli, docmap, fill, flow, publish, spec  # noqa: E402 - 同上
from wrapup import gitrepo, safety  # noqa: E402 - 同上
from wrapup.errors import StopError  # noqa: E402 - 同上


class CreateTest(NewProjectCase):
    """建立全新的專案。"""

    def test_preview_touches_nothing(self) -> None:
        """沒加 --go 時，專案、Obsidian、登記都不能動。"""
        said = self.run_flow(go=False)
        self.assertIn("這是預覽", said)
        self.assertFalse(self.root.exists())
        self.assertEqual([], list(self.vault.rglob("*")))
        self.assertFalse(self.book.exists())

    def test_everything_is_ready_after_one_run(self) -> None:
        """跑一次就有骨架、門禁、地圖、駕駛艙、登記和一個乾淨的提交。"""
        self.run_flow(scale="full")
        self.assertEqual([], self.problems)
        self.assertEqual("", git(self.root, "status", "--porcelain"))
        self.assertEqual("main", git(self.root, "branch", "--show-current"))
        for name in (".claude/settings.json", ".agents/hooks.json", "docs/MAP.svg", ".gitignore"):
            self.assertTrue((self.root / name).is_file(), name)
        self.assertIn("文件地圖", self.cockpit.read_text(encoding="utf-8"))
        self.assertTrue((self.notes / "00 文件地圖.md").is_file())
        entry = json.loads(self.book.read_text(encoding="utf-8"))["my-app"]
        self.assertEqual(self.root.as_posix(), entry["path"])
        self.assertIn("審查員設定", self.read("docs/MAP.md"))

    def test_blanks_are_filled(self) -> None:
        """不能留下沒填的空格，也不能帶到帳號以外的個人資料。"""
        self.run_flow()
        for path in self.root.rglob("*.md"):
            self.assertIsNone(fill.LEFT.search(path.read_text(encoding="utf-8")), path)
        self.assertIn("幫老師點名", self.read("ANTIGRAVITY.md"))
        self.assertIn("github.com/someone/my-app", self.read("handoff.md"))
        self.assertNotIn("Google Drive 專案資料夾", self.read("ANTIGRAVITY.md"))
        self.assertNotIn("規格.md) |", self.read("docs/MAP.md"))

    def test_the_hooks_really_block(self) -> None:
        """裝好的收尾 Hook 真的會擋：太長的程式、沒登記的文件。"""
        self.run_flow()
        hook = [sys.executable, str(self.root / ".claude/hooks/stop_check.py")]
        done = subprocess.run(hook, input=b"{}", cwd=self.root, capture_output=True)
        self.assertEqual(0, done.returncode, done.stderr.decode("utf-8"))
        self.write("app.py", "x = 1\n" * 500)
        self.write("docs/new.md", "# 新文件\n")
        done = subprocess.run(hook, input=b"{}", cwd=self.root, capture_output=True)
        said = done.stderr.decode("utf-8")
        self.assertEqual(2, done.returncode)
        self.assertIn("app.py：500 行", said)
        self.assertIn("沒登記：docs/new.md", said)

    def test_traits_change_the_rules(self) -> None:
        """教育、知識庫、大檔各自加上該有的規定和資料夾。"""
        self.run_flow("edu", "kb", "files")
        self.assertIn("本專案必守", self.read("ANTIGRAVITY.md"))
        self.assertIn("**H5（學生資料去識別化）**", self.read("rubric.md"))
        self.assertIn("Google Drive 專案資料夾", self.read("ANTIGRAVITY.md"))
        self.assertTrue((self.root / "Clipping").is_dir())
        self.assertIn("唯讀資料規則", self.read("docs/MAP.md"))

    def test_running_again_changes_nothing(self) -> None:
        """再跑一次不會多出提交，也不會改到東西。"""
        self.run_flow()
        before = git(self.root, "rev-parse", "HEAD")
        self.assertIn("沒有新的檔要提交", self.run_flow())
        self.assertEqual(before, git(self.root, "rev-parse", "HEAD"))


class ExistingTest(NewProjectCase):
    """接手原本就有的專案。"""

    def setUp(self) -> None:
        """有自己的規則檔、規格、交接單，還有沒提交的改動。"""
        super().setUp()
        self.write("ANTIGRAVITY.md", "# 我的規則\n")
        self.write("handoff.md", "# 交接單\n\n## 下一步\n- 甲\n")
        self.write("specs/前期調研.md", "# 前期調研結果\n")
        self.write("big.py", "x = 1\n" * 500)
        git(self.root, "init", "-q", "-b", "work")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "一")
        self.write("mine.txt", "還沒提交\n")

    def test_only_missing_files_are_added(self) -> None:
        """原本的檔不覆蓋，別人的改動不提交，舊程式記成舊帳。"""
        self.run_flow()
        self.assertEqual([], self.problems)
        self.assertEqual("# 我的規則\n", self.read("ANTIGRAVITY.md"))
        self.assertEqual("?? mine.txt", git(self.root, "status", "--porcelain"))
        self.assertEqual("work", git(self.root, "branch", "--show-current"))
        self.assertEqual("2", git(self.root, "rev-list", "--count", "HEAD"))
        self.assertIn('"big.py"', self.read("scripts/structure.config.json"))
        self.assertIn("前期調研結果 | 再看 |", self.read("docs/MAP.md"))
        self.assertIn("docs/MAP.md", self.read("handoff.md"))

    def test_staged_work_stops(self) -> None:
        """暫存區有別人的東西時不能動。"""
        git(self.root, "add", "mine.txt")
        self.assert_stops("暫存區")
        self.assertFalse((self.root / "scripts").exists())

    def test_the_cockpit_only_gets_one_line(self) -> None:
        """原本就有的駕駛艙只加一行連結，而且先備份。"""
        self.cockpit.parent.mkdir()
        self.cockpit.write_bytes("# 我的\r\n\r\n## 進度\r\n- 甲\r\n".encode())
        self.run_flow()
        text = self.cockpit.read_bytes().decode("utf-8")
        self.assertEqual(1, text.count("文件地圖]]"))
        self.assertTrue(text.endswith("## 進度\r\n- 甲\r\n"))
        self.assertEqual(1, len(list((self.tmp / "home/紀錄").iterdir())))


class SafetyTest(NewProjectCase):
    """位置不對、名稱不對、有金鑰，都要停。"""

    def test_bad_places(self) -> None:
        """雲端硬碟裡、別的 Git 專案裡面都不行。"""
        self.root = self.tmp / "OneDrive/my-app"
        self.assert_stops("雲端硬碟")
        git(self.tmp, "init", "-q")
        self.root = self.tmp / "my-app"
        self.assert_stops("不能在裡面再建一個")
        self.assertFalse(self.root.exists())

    def test_bad_names(self) -> None:
        """英文代號和名稱不能用時，說清楚怎麼改。"""
        good = {"name": NAME, "repo": "my-app", "goal": "目標", "root": self.root}
        for change in ({"repo": "My App"}, {"name": "a/b"}, {"name": " 甲"}, {"goal": ""}):
            with self.subTest(change), self.assertRaises(StopError):
                spec.Spec(**{**good, **change}).check()

    def test_a_failed_gate_leaves_no_commit(self) -> None:
        """檢查沒過就不提交；修好後再跑，只提交自己放的檔。"""
        broken = StopError("「門禁檢核」沒過")
        with mock.patch.object(flow.gates, "before_commit", side_effect=broken):
            self.assert_stops("門禁檢核")
        self.write("mine.txt", "別人的\n")
        self.run_flow()
        self.assertEqual("?? mine.txt", git(self.root, "status", "--porcelain"))
        self.assertEqual("1", git(self.root, "rev-list", "--count", "HEAD"))

    def test_a_template_blank_nobody_fills_is_noticed(self) -> None:
        """範本改了空格的寫法，要說出來，不能留在新專案裡。"""
        made = spec.Spec(NAME, "my-app", "目標", self.root)
        with self.assertRaises(StopError):
            fill.fill("a.md", "<用 2～3 行", made, fill.Facts("o", "2026-01-01"))


class BulkheadTest(NewProjectCase):
    """附加的東西壞了，專案還是要建好，並說出少了什麼。"""

    def test_no_obsidian(self) -> None:
        """沒有 Obsidian 庫的電腦照樣建好，交接單寫等補建。"""
        self.obsidian = (None, False)
        self.run_flow()
        self.assertEqual([], self.problems)
        self.assertIn("再跑一次 init-project 補駕駛艙", self.read("handoff.md"))
        self.assertTrue((self.root / "docs/MAP.svg").is_file())
        self.assertEqual("", git(self.root, "status", "--porcelain"))

    def test_each_extra_can_break_alone(self) -> None:
        """駕駛艙寫不進去、專案清單壞掉，都只少那一樣。"""
        self.book.parent.mkdir()
        self.book.write_text("{壞掉", encoding="utf-8")
        with mock.patch.object(flow.cockpit, "ensure", side_effect=PermissionError("鎖住")):
            self.run_flow()
        said = "\n".join(self.problems)
        self.assertIn("「駕駛艙」沒有做成", said)
        self.assertIn("「登記」沒有做成", said)
        self.assertEqual("{壞掉", self.book.read_text(encoding="utf-8"))
        self.assertEqual("1", git(self.root, "rev-list", "--count", "HEAD"))

    def test_a_document_without_a_title_is_reported(self) -> None:
        """原本的文件沒有標題時，程式不會亂寫說明，要叫人補。"""
        self.write("docs/a.md", "沒有標題\n")
        self.run_flow()
        self.assertIn("還沒寫看什麼：a", "\n".join(self.problems))
        self.assertIn(docmap.TODO, self.read("docs/MAP.md"))


class GithubTest(NewProjectCase):
    """上傳之前的關卡。GitHub 用本機的空 repo 代替。"""

    def setUp(self) -> None:
        """攔下 gh，記錄有沒有被叫到。"""
        super().setUp()
        git(self.tmp, "init", "-q", "--bare", "-b", "main", "far.git")
        self.called: list[list[str]] = []
        self.private = True
        real = gitrepo.git

        def redirect(root: Path, *words: str, **more: object) -> str:
            far = str(self.tmp / "far.git")
            return real(root, *[far if x.endswith("/my-app.git") else x for x in words], **more)

        for target, name, value in (
            (publish.gitrepo, "git", redirect),
            (safety, "is_private", lambda root: self.private),
        ):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        done = publish.run([sys.executable, "-c", ""], self.tmp)
        patcher = mock.patch.object(
            publish, "run", lambda words, *a, **k: (self.called.append(words), done)[1]
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def far_commits(self) -> int:
        """假的 GitHub 上有幾個分支。"""
        return len(git(self.tmp / "far.git", "branch").splitlines())

    def test_a_private_repo_is_created_and_pushed(self) -> None:
        """建立時一定帶 --private，推完本機和線上一致。"""
        self.assertIn("GitHub（私有）", self.run_flow(github=True))
        self.assertEqual([["gh", "repo", "create", "someone/my-app", "--private"]], self.called)
        self.assertEqual(1, self.far_commits())

    def test_nothing_is_pushed_unless_it_is_private(self) -> None:
        """查不到是私有的，就不能推。"""
        self.private = False
        self.assert_stops("沒有推上去", github=True)
        self.assertEqual(0, self.far_commits())

    def test_old_commits_are_checked_too(self) -> None:
        """以前提交過又刪掉的金鑰，推上去還是看得到，要停。"""
        self.write("old.py", SECRET)
        git(self.root, "init", "-q", "-b", "main")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "一")
        git(self.root, "rm", "-q", "old.py")
        git(self.root, "commit", "-qm", "二")
        self.assert_stops("old.py（疑似金鑰）", github=True)
        self.assertEqual([], self.called)

    def test_another_remote_is_left_alone(self) -> None:
        """已經接到別的遠端時不能動它。"""
        git(self.tmp, "init", "-q", "-b", "main", "my-app")
        git(self.root, "remote", "add", "origin", "https://example.com/x.git")
        self.assert_stops("已經有遠端", github=True)
        self.assertEqual([], self.called)


class CliTest(NewProjectCase):
    """指令列。"""

    def test_exit_codes(self) -> None:
        """預覽 0、停下 1、有附加項目沒做成 3。"""
        words = [NAME, "--goal", "目標", "--owner", "o", "--path", str(self.root)]
        with mock.patch("builtins.print"):
            self.assertEqual(0, cli.main([*words, "--repo", "my-app"]))
            self.assertEqual(1, cli.main([*words, "--repo", "My App"]))
            with mock.patch.object(flow.register, "add", side_effect=OSError("滿了")):
                self.assertEqual(3, cli.main([*words, "--repo", "my-app", "--go"]))


if __name__ == "__main__":
    unittest.main()
