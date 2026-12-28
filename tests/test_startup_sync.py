"""開工套件：健檢和同步。重點是不該動的時候一個檔都不能動。"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

SKILLS = Path(__file__).resolve().parents[1] / ".agents/skills"
sys.path[:0] = [str(SKILLS / "start-work/scripts"), str(SKILLS / "end-work/scripts")]

from startup import dotfiles, health, locate, sync  # noqa: E402 - 要先加路徑才找得到
from wrapup import chezmoi, gitrepo, process, settings  # noqa: E402 - 同上
from wrapup.errors import StopError  # noqa: E402 - 同上


def git(root: Path, *args: str) -> str:
    """跑 git，失敗就讓測試失敗。"""
    done = subprocess.run(
        ["git", *args], cwd=root, check=True, capture_output=True, encoding="utf-8"
    )
    return done.stdout.strip()


class RepoCase(unittest.TestCase):
    """一個假遠端、本機一份、另一台電腦一份。"""

    def setUp(self) -> None:
        """建立三個資料夾。"""
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name).resolve()
        git(self.tmp, "init", "-q", "--bare", "-b", "main", "far.git")
        self.here, self.other = self.tmp / "here", self.tmp / "other"
        git(self.tmp, "clone", "-q", "far.git", "here")
        self.identify(self.here)
        self.commit(self.here, "a.txt", "1")
        git(self.here, "push", "-qu", "origin", "main")
        git(self.tmp, "clone", "-q", "far.git", "other")
        self.identify(self.other)

    def identify(self, root: Path) -> None:
        """設定假的作者，並關掉換行轉換。"""
        for key, value in (("user.name", "t"), ("user.email", "t@example.com")):
            git(root, "config", key, value)
        git(root, "config", "core.autocrlf", "false")

    def commit(self, root: Path, name: str, text: str) -> None:
        """寫一個檔並提交。"""
        (root / name).write_text(text, encoding="utf-8", newline="\n")
        git(root, "add", "-f", name)
        git(root, "commit", "-qm", f"改 {name}")

    def far_moves(self, name: str = "b.txt", text: str = "2") -> None:
        """另一台電腦推了新的提交。"""
        self.commit(self.other, name, text)
        git(self.other, "push", "-q")

    def head(self) -> str:
        """本機目前的提交。"""
        return git(self.here, "rev-parse", "HEAD")


class SyncTest(RepoCase):
    """只有乾淨而且純粹落後時才更新。"""

    def assert_untouched(self, reason: str) -> sync.State:
        """沒有更新，而且說得出原因。"""
        before = self.head()
        state = sync.update(self.here, may_pull=True)
        self.assertEqual(before, self.head())
        self.assertEqual([], state.pulled)
        self.assertIn(reason, "\n".join(state.notes))
        return state

    def test_clean_and_behind_is_updated(self) -> None:
        """乾淨而且落後：更新到最新，並列出更新了什麼。"""
        self.far_moves()
        state = sync.update(self.here, may_pull=True)
        self.assertEqual(self.head(), git(self.other, "rev-parse", "HEAD"))
        self.assertIn("改 b.txt", state.pulled[0])
        self.assertEqual((0, 0, []), (state.behind, state.ahead, state.waiting))

    def test_dirty_tree_is_not_updated(self) -> None:
        """有沒提交的檔（改過的或新的）都不更新。"""
        self.far_moves()
        for name in ("a.txt", "新檔.txt"):
            with self.subTest(name):
                (self.here / name).write_text("我的", encoding="utf-8")
                state = self.assert_untouched("有沒提交的檔")
                self.assertIn(name, "".join(state.dirty))
                self.assertEqual(1, len(state.waiting))
                self.assertEqual("我的", (self.here / name).read_text(encoding="utf-8"))
                git(self.here, "clean", "-qfd")
                git(self.here, "checkout", "-q", "--", ".")

    def test_diverged_is_not_merged(self) -> None:
        """兩邊都有新提交：不合併。"""
        self.far_moves()
        self.commit(self.here, "c.txt", "3")
        state = self.assert_untouched("各有新的提交")
        self.assertEqual((1, 1), (state.behind, state.ahead))

    def test_ignored_local_file_is_not_overwritten(self) -> None:
        """遠端新增的檔和本機被忽略的檔同名時，不能蓋掉本機的。"""
        self.commit(self.here, ".gitignore", ".env\n")
        git(self.here, "push", "-q")
        git(self.other, "pull", "-q")
        (self.here / ".env").write_text("本機的設定", encoding="utf-8")
        self.far_moves(".env", "遠端的")
        self.assert_untouched("快轉沒有成功")
        self.assertEqual("本機的設定", (self.here / ".env").read_text(encoding="utf-8"))

    def test_not_allowed_only_reports(self) -> None:
        """不准更新時（例如 dotfiles）只回報落後幾個。"""
        self.far_moves()
        before = self.head()
        state = sync.update(self.here, may_pull=False)
        self.assertEqual((before, 1), (self.head(), len(state.waiting)))

    def test_offline_uses_local_version(self) -> None:
        """連不上遠端：說清楚，不更新，也不會洩漏網址裡的帳密。"""
        self.far_moves()
        git(self.here, "fetch", "-q")
        git(self.here, "remote", "set-url", "origin", "https://user:pw123@localhost:1/x.git")
        state = self.assert_untouched("抓遠端沒有成功")
        self.assertNotIn("pw123", "\n".join(state.notes))

    def test_no_remote_no_upstream_and_detached(self) -> None:
        """沒有遠端分支、遠端分支不見、不在分支上，都說得出來。"""
        git(self.here, "checkout", "-qb", "mine")
        self.assert_untouched("沒有對應的遠端分支")
        git(self.here, "config", "branch.mine.remote", "origin")
        git(self.here, "config", "branch.mine.merge", "refs/heads/mine")
        self.assert_untouched("已經被刪掉")
        self.assertEqual(("mine", 0, 0), gitrepo.position(self.here))
        git(self.here, "checkout", "-q", "--detach")
        self.assert_untouched("不在任何分支上")
        git(self.here, "remote", "remove", "origin")
        self.assert_untouched("沒有設定遠端")

    def test_dotfiles_are_never_updated(self) -> None:
        """設定庫落後也只回報，不套用。"""
        self.far_moves()
        before = self.head()
        called = []
        with (
            mock.patch.object(chezmoi, "installed", lambda: True),
            mock.patch.object(chezmoi, "source", lambda: self.here),
            mock.patch.object(chezmoi, "call", lambda *a: called.append(a) or "MM z\n M x\n M y\n"),
        ):
            found = dotfiles.look()
        self.assertEqual((1, before), (found.state.behind, self.head()))
        self.assertEqual((1, 2), (found.edited_here, found.newer_there))
        self.assertEqual([("status",)], called)

    def test_half_finished_update_is_reported(self) -> None:
        """更新到一半失敗：說清楚哪些檔是遠端的，不能說維持原狀。"""
        self.far_moves()
        real = gitrepo.git

        def half(root: Path, *args: str, **more: object) -> str:
            if args[0] == "merge":
                (self.here / "b.txt").write_text("遠端的半套", encoding="utf-8")
                raise StopError("檔案被別的程式開著")
            return real(root, *args, **more)

        with mock.patch.object(gitrepo, "git", half):
            state = sync.update(self.here, may_pull=True)
        self.assertTrue(state.broken)
        self.assertEqual(["?? b.txt"], state.dirty)
        self.assertIn("不是你改的", "".join(state.notes))

    @unittest.skipUnless(sys.platform == "win32", "只有 Windows 會鎖住開著的檔")
    def test_a_file_held_open_by_another_program(self) -> None:
        """真的有程式開著檔案時，也看得出更新到一半。"""
        self.commit(self.other, "a.txt", "遠端的新內容")
        self.commit(self.other, "z.txt", "1")
        git(self.other, "push", "-q")
        sync.update(self.here, may_pull=True)
        self.commit(self.other, "a.txt", "更新的內容")
        self.commit(self.other, "z.txt", "2")
        git(self.other, "push", "-q")
        with (self.here / "z.txt").open(encoding="utf-8"):
            state = sync.update(self.here, may_pull=True)
        self.assertTrue(state.broken, state)
        self.assertIn("a.txt", "".join(state.dirty))

    def test_unfinished_git_work_is_left_alone(self) -> None:
        """做到一半的 bisect 之類，不更新。"""
        self.far_moves()
        git(self.here, "bisect", "start")
        self.assert_untouched("BISECT_START")

    def test_settings_cannot_hide_new_files(self) -> None:
        """使用者關掉「顯示新檔」時，還是看得到，也不會更新。"""
        self.far_moves()
        git(self.here, "config", "status.showUntrackedFiles", "no")
        (self.here / "新檔.txt").write_text("我的", encoding="utf-8")
        self.assert_untouched("有沒提交的檔")

    def test_deleted_far_branch_is_not_called_in_step(self) -> None:
        """遠端分支被刪掉後，不能說和遠端一致。"""
        git(self.here, "checkout", "-qb", "feat")
        git(self.here, "push", "-qu", "origin", "feat")
        git(self.other, "push", "-q", "origin", "--delete", "feat")
        self.assert_untouched("feat 已經被刪掉")

    def test_two_at_once_do_not_disturb_each_other(self) -> None:
        """兩個視窗同時抓同一個資料夾，不會誤報抓不到。"""
        self.far_moves()
        with ThreadPoolExecutor(2) as pool:
            runs = [pool.submit(sync.update, self.here, False) for _ in range(2)]
            states = [run.result() for run in runs]
        self.assertEqual([[], []], [state.notes for state in states])


class DotfilesTest(RepoCase):
    """設定庫查不到時，說明原因，其他照常。"""

    def look(self, **fakes: object) -> dotfiles.Dotfiles:
        """用假的 chezmoi 看一次。"""
        done = process.Done(**fakes)
        with mock.patch.object(chezmoi, "installed", lambda: True):
            with mock.patch.object(
                chezmoi, "run", lambda words, *_, **__: self.answer(words, done)
            ):
                return dotfiles.look()

    def answer(self, words: list[str], status: process.Done) -> process.Done:
        """source-path 給本機資料夾，並在錯誤輸出印警告。"""
        warning = "chezmoi: warning: 設定檔範本改過\n"
        return process.Done(0, f"{self.source}\n", warning) if "source-path" in words else status

    def setUp(self) -> None:
        """設定庫就用本機那一份。"""
        super().setUp()
        self.source = self.here

    def test_warnings_are_not_counted_as_differences(self) -> None:
        """警告印在錯誤輸出，不能算成一項差異，也不能混進路徑。"""
        found = self.look(code=0, out="", err="chezmoi: warning\n")
        self.assertEqual((0, 0, []), (found.edited_here, found.newer_there, found.state.notes))
        self.assertEqual("main", found.state.branch)

    def test_failed_status_keeps_what_is_known(self) -> None:
        """差異查不成時，分支和落後幾個照樣要說。"""
        self.far_moves()
        found = self.look(code=1, err="範本有錯")
        self.assertEqual(("main", 1), (found.state.branch, found.state.behind))
        self.assertIn("範本有錯", "".join(found.state.notes))

    def test_not_set_up_yet(self) -> None:
        """有裝但沒設定過：說明，不能當掉。"""
        self.source = self.tmp / "沒有這個資料夾"
        self.assertIn("chezmoi init", "".join(self.look(code=0).state.notes))


class HealthTest(RepoCase):
    """資料夾放錯地方或 .git 壞掉要擋下。"""

    def test_healthy(self) -> None:
        """正常的專案沒有阻擋也沒有提醒。"""
        self.assertEqual(health.Health(), health.check(self.here))

    def test_cloud_folders(self) -> None:
        """各家雲端硬碟都認得，名字像的專案不誤擋。"""
        for path in (
            "G:/我的雲端硬碟/x",
            "G:/My Drive/x",
            "C:/Users/demo/OneDrive - 公司/x",
            "C:/Users/demo/Dropbox/x",
            "C:/Users/demo/iCloudDrive/x",
            "G:/共用雲端硬碟/x",
            "G:/Shared drives/x",
            "C:/Users/demo/OneDrive/x",
            "/Users/demo/Library/CloudStorage/GoogleDrive-<email> Drive/x",
            "/Users/demo/Library/Mobile Documents/x",
        ):
            self.assertTrue(health.in_cloud(Path(path)), path)
        for path in (
            "C:/Users/demo/Projects/dropbox-sync",
            "C:/Users/demo/Projects/my drive notes",
            "C:/Users/demo/Projects/onedrive-tool",
            "C:/Users/demo/Projects/googledrivetool",
        ):
            self.assertFalse(health.in_cloud(Path(path)), path)

    def test_cloud_repo_is_blocked(self) -> None:
        """放在雲端又有 .git：擋下，並指出搬家說明。"""
        root = self.tmp / "Dropbox/repo"
        (root / ".git").mkdir(parents=True)
        (root / "已搬家-README.md").write_text("x", encoding="utf-8")
        self.assertIn("已搬家-README.md", health.check(root).blocks[0])

    def test_new_place_written_in_the_handoff_is_shown(self) -> None:
        """交接單寫了已經搬家，就把那一行印出來，不再問要不要搬。"""
        root = self.tmp / "Dropbox/repo"
        (root / ".git").mkdir(parents=True)
        (root / "handoff.md").write_text("- 已搬到 C:/Projects/repo", encoding="utf-8")
        self.assertIn("C:/Projects/repo", health.check(root).blocks[0])

    def test_lock_that_disappears_is_not_a_crash(self) -> None:
        """剛找到就被別的程式收掉的鎖，當成沒有。"""
        self.assertFalse(health._is_old(self.here / "沒有.lock", time.time()))

    def test_broken_git_inside_another_project(self) -> None:
        """自己的 .git 壞了，不能去動上層的專案。"""
        inner = self.here / "inner"
        (inner / ".git").mkdir(parents=True)
        self.assertIn("上層的另一個專案", health.check(inner).blocks[0])

    def test_lost_history_blocks_even_when_offline(self) -> None:
        """本機提交不見了：連不上遠端或遠端叫別的名字，都要擋。"""
        git(self.here, "remote", "rename", "origin", "github")
        git(self.here, "checkout", "-q", "--orphan", "lost")
        self.assertIn(".git 可能壞了", health.check(self.here).blocks[0])
        new = self.tmp / "new"
        git(self.tmp, "init", "-q", "new")
        self.assertEqual([], health.check(new).blocks)
        git(new, "remote", "add", "far", "https://localhost:1/x.git")
        self.assertIn("問不到遠端", health.check(new).blocks[0])

    def test_old_lock_blocks_but_new_lock_does_not(self) -> None:
        """殘留的鎖定檔擋下，剛出現的不擋，而且都不會被刪掉。"""
        lock = self.here / ".git/index.lock"
        lock.touch()
        self.assertEqual([], health.check(self.here).blocks)
        old = time.time() - 600
        os.utime(lock, (old, old))
        self.assertIn("鎖定檔", health.check(self.here).blocks[0])
        self.assertTrue(lock.exists())

    def test_lock_is_found_from_a_worktree(self) -> None:
        """在 worktree 裡開工，主資料夾的鎖定檔也看得到。"""
        git(self.here, "worktree", "add", "-q", str(self.tmp / "tree"))
        lock = self.here / ".git/packed-refs.lock"
        lock.touch()
        os.utime(lock, (1, 1))
        self.assertTrue(health.check(self.tmp / "tree").blocks)

    def test_broken_git_is_blocked(self) -> None:
        """讀不懂 .git，或本機沒有提交但遠端有，都擋下。"""
        git(self.here, "checkout", "-q", "--orphan", "lost")
        self.assertIn(".git 可能壞了", health.check(self.here).blocks[0])
        (self.here / ".git/HEAD").unlink()
        self.assertIn("讀不懂", health.check(self.here).blocks[0])

    def test_project_doctor(self) -> None:
        """專案自己的健檢：2 是阻擋，1 是提醒，壞掉要說出來。"""
        script = self.here / health.DOCTOR
        script.parent.mkdir()
        cases = {
            "print('[阻擋] 有金鑰'); raise SystemExit(2)": ("blocks", "有金鑰"),
            "print('[OK] 好\\n[提醒] 太久沒推'); raise SystemExit(1)": ("warnings", "太久沒推"),
            "raise ValueError('壞了')": ("warnings", "壞了"),
            "raise SystemExit(5)": ("warnings", "結束碼 5"),
        }
        for code, (kind, words) in cases.items():
            with self.subTest(code):
                script.write_text(code, encoding="utf-8")
                found = getattr(health.check(self.here), kind)
                self.assertIn(words, "\n".join(found))

    def test_not_a_repo(self) -> None:
        """不是 Git 專案只提醒，不擋。"""
        found = health.check(self.tmp)
        self.assertEqual(([], 1), (found.blocks, len(found.warnings)))


class LocateTest(RepoCase):
    """找專案資料夾。"""

    def test_names_and_folders(self) -> None:
        """子資料夾會往上找到專案；清單裡的名字優先；都不是就停。"""
        (self.here / "src/deep").mkdir(parents=True)
        self.assertEqual(self.here, locate.project_root(str(self.here / "src/deep")))
        book = self.tmp / "projects.json"
        book.write_text(
            f'{{"甲": {{"path": "{self.here.as_posix()}", "checks": []}}}}', encoding="utf-8"
        )
        with mock.patch.object(settings, "HOME", self.tmp):
            self.assertEqual(self.here, locate.project_root("甲"))
            with self.assertRaises(StopError):
                locate.project_root("沒有這個專案")


if __name__ == "__main__":
    unittest.main()
