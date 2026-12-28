"""建新專案：審查時抓到過的問題，一個一個守住。"""

from __future__ import annotations

import os
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from newproject_case import SECRET, NewProjectCase, git  # noqa: E402 - 要先加路徑

# isort: split
from newproject import docmap, fill, spec  # noqa: E402 - 同上
from wrapup import safety  # noqa: E402 - 同上
from wrapup.errors import StopError  # noqa: E402 - 同上
from wrapup.privacy import Guard  # noqa: E402 - 同上


def link(path: Path, target: Path) -> None:
    """做一個連到別處的資料夾；Windows 用 junction，不需要管理員。"""
    if sys.platform == "win32":
        words = ["cmd", "/c", "mklink", "/J", str(path), str(target)]
        subprocess.run(words, check=True, capture_output=True)
    else:
        os.symlink(target, path, target_is_directory=True)


class OwnedByUserTest(NewProjectCase):
    """使用者自己的東西不能被動到、也不能被提交。"""

    def start(self) -> None:
        """一個已經提交過的專案。"""
        git(self.root, "init", "-q", "-b", "main")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "一")

    def test_unsaved_handoff_is_linked_but_not_committed(self) -> None:
        """交接單有還沒提交的內容：加連結，但不幫忙提交。"""
        self.write("handoff.md", "# 交接\n\n## 下一步\n")
        self.start()
        self.write("handoff.md", "# 交接\n\n## 下一步\n- 私人草稿\n")
        self.assertIn("沒有幫你提交", self.run_flow())
        self.assertIn("docs/MAP.md", self.read("handoff.md"))
        self.assertNotIn("私人草稿", git(self.root, "show", "HEAD:handoff.md"))

    def test_handoff_without_git_is_not_committed(self) -> None:
        """還沒用 Git 的資料夾也一樣。"""
        self.write("handoff.md", "# 交接\n- 私人草稿\n")
        self.assertIn("沒有幫你提交", self.run_flow())
        self.assertEqual("?? handoff.md", git(self.root, "status", "--porcelain"))

    def test_own_picture_is_kept(self) -> None:
        """原本就有同名的圖，要停下，不能重畫蓋掉。"""
        self.write("docs/MAP.svg", "<svg>我畫的</svg>")
        self.assert_stops("改名")
        self.assertEqual("<svg>我畫的</svg>", self.read("docs/MAP.svg"))

    def test_links_to_other_places_stop(self) -> None:
        """資料夾其實連到別處，檔案會寫到專案外面。"""
        outside = self.tmp / "outside"
        outside.mkdir()
        self.root.mkdir()
        link(self.root / "specs", outside)
        self.assert_stops("專案外面")
        self.assertEqual([], list(outside.iterdir()))

    def test_a_file_where_a_folder_belongs(self) -> None:
        """同名但種類不對，要在動手前就停。"""
        self.write("scripts", "這是檔案")
        self.assert_stops("請先改名")
        self.assertEqual(["scripts"], [x.name for x in self.root.iterdir()])

    def test_worktree_and_detached_head_stop(self) -> None:
        """分身資料夾、不在分支上，提交了會找不到。"""
        self.write("a.txt", "a")
        self.start()
        main, self.root = self.root, self.tmp / "other/my-app"
        git(main, "worktree", "add", "-q", "-b", "feat", str(self.root))
        self.assert_stops("分身")
        self.root = main
        git(main, "checkout", "-q", "--detach")
        self.assert_stops("分支")

    def test_ignored_files_stop_before_anything_is_written(self) -> None:
        """專案的 .gitignore 會忽略要放的檔，先說，不要做到一半。"""
        self.write(".gitignore", "docs/\n")
        self.start()
        self.assert_stops(".gitignore")
        self.assertEqual("", git(self.root, "status", "--porcelain"))


class RunAgainTest(NewProjectCase):
    """停下之後修好，再跑一次要接得上。"""

    def test_a_blocked_commit_can_be_retried(self) -> None:
        """提交前的 Hook 擋下來，暫存區要清乾淨。"""
        self.root.mkdir()
        git(self.root, "init", "-q", "-b", "main")
        hook = self.root / ".git/hooks/pre-commit"
        hook.write_bytes(b"#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        self.assert_stops("commit")
        self.assertEqual("", git(self.root, "diff", "--cached", "--name-only"))
        hook.unlink()
        self.run_flow()
        self.assertEqual("", git(self.root, "status", "--porcelain"))

    def test_upgrade_to_full(self) -> None:
        """輕量升級成完整，新的文件要登記進地圖。"""
        self.run_flow()
        self.run_flow(scale="full")
        self.assertEqual([], self.problems)
        self.assertEqual(1, self.read("docs/MAP.md").count("(../specs/規格.md)"))
        self.assertEqual("", git(self.root, "status", "--porcelain"))

    def test_finished_descriptions_are_committed(self) -> None:
        """把「待寫」補好再跑一次，地圖要一起提交。"""
        self.write("memo.md", "沒有標題\n")
        self.run_flow()
        self.assertTrue(self.problems)
        self.write("docs/MAP.md", self.read("docs/MAP.md").replace(docmap.TODO, "備忘"))
        self.run_flow()
        self.assertEqual([], self.problems)
        self.assertEqual("?? memo.md", git(self.root, "status", "--porcelain"))


class ContentTest(NewProjectCase):
    """放進去的內容要對得上這個專案。"""

    def test_goal_is_copied_as_written(self) -> None:
        """目標裡的角括號和反斜線照原樣，不當成空格。"""
        goal = r"讀 <專案名稱> 和 <email>，存到 C:\1"
        made = spec.Spec("甲", "a", goal, self.root)
        text = "- **目標**：<用 2～3 行說明>\n<專案名稱>"
        self.assertIn(goal, fill.fill("a.md", text, made, fill.Facts("o", "2026-01-01")))

    def test_small_projects_do_not_mention_missing_files(self) -> None:
        """輕量專案沒有規格檔和雲端資料夾，文件不能叫人去看。"""
        self.run_flow()
        said = "".join(self.read(x) for x in ("AGENTS.md", "handoff.md", "rubric.md"))
        self.assertNotIn("規格.md", said)
        self.assertNotIn("上述 Google Drive", self.read("ANTIGRAVITY.md"))

    def test_nothing_is_owed_on_the_first_day(self) -> None:
        """新專案一開始不該帶著範本自己的舊帳。"""
        self.run_flow(scale="full")
        done = subprocess.run(
            [sys.executable, "scripts/check_structure.py"], cwd=self.root, capture_output=True
        )
        self.assertIn("還有 0 項舊帳", done.stdout.decode("utf-8"))

    def test_cloud_words_in_the_name_are_fine(self) -> None:
        """專案叫 dropbox-sync，不是放在 Dropbox 裡。"""
        self.root = self.tmp / "dropbox-sync"
        self.run_flow()
        self.assertEqual([], self.problems)


class HistoryTest(NewProjectCase):
    """第一次推送前，整段歷史都要看。"""

    def test_every_hiding_place_is_checked(self) -> None:
        """檔名、提交訊息、第一個提交、看起來像檔頭的行。"""
        phone = "09" + "12345678"
        cases = {
            "檔名": (f"note-{phone}.txt", "hi\n", "一"),
            "訊息": ("a.txt", "hi\n", SECRET),
            "檔頭": ("b.txt", "++ " + SECRET, "一"),
            "改名": ("key.pem", "hi\n", "一"),
        }
        for name, (file, text, message) in cases.items():
            with self.subTest(name):
                self.root = self.tmp / name
                self.write(file, text)
                git(self.root, "init", "-q", "-b", "main")
                git(self.root, "config", "log.showRoot", "false")
                git(self.root, "add", "-A")
                git(self.root, "commit", "-qm", message)
                git(self.root, "mv", file, "ok.txt")
                git(self.root, "commit", "-qm", "二")
                with self.assertRaises(StopError):
                    safety.scan_history(self.root, Guard())


if __name__ == "__main__":
    unittest.main()
