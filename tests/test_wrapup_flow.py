"""收工套件：整個流程，特別是不該寫、不該推的情況。"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[1] / ".agents/skills/end-work/scripts"
sys.path.insert(0, str(SCRIPTS))

from wrapup import flow, safety, settings, summary  # noqa: E402 - 要先加路徑才找得到
from wrapup.errors import StopError  # noqa: E402 - 同上

HANDOFF = """# 交接單

- **最後更新時間**：2026-01-01（舊的）

## 🔎 問什麼，查哪裡
| 問 | 看 |

## ❌ 失敗／待修
- 無。

## ⏸️ 受阻／等外部條件
- 等外部回覆標註規則
  - 12-20 問過一次
- 等硬體到貨

## 🧪 未驗證
- 手機沒看過

## 🎯 下一步
1. 先修登入
"""
COCKPIT = (
    "# 駕駛艙\n\n## ✅ 進度里程碑\n- [x] **2026-01-01 (Win)**：甲\n"
    "- [x] **2026-02-01 (Win)**：乙\n\n---\n\n## 🎯 接續\n- 丙\n"
)
GOOD = """標題：fix(login): 修好登入
署名：Claude <bot@example.com>
## 完成
- 登入修好了（3 個測試過）
## 失敗
- 登出還會當掉
## 解決
- 等外部回覆標註規則
"""


def git(root: Path, *args: str) -> str:
    """跑 git，失敗就讓測試失敗。"""
    done = subprocess.run(
        ["git", *args], cwd=root, check=True, capture_output=True, encoding="utf-8"
    )
    return done.stdout


class FlowTest(unittest.TestCase):
    """用假專案、假遠端和假的 Obsidian 庫走流程。"""

    def setUp(self) -> None:
        """建立假的環境。"""
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name)
        self.root, self.vault = self.tmp / "repo", self.tmp / "vault"
        git(self.tmp, "init", "-q", "--bare", "-b", "main", "far.git")
        git(self.tmp, "init", "-q", "-b", "main", "repo")
        for key, value in (("name", "t"), ("email", "t@example.com")):
            git(self.root, "config", f"user.{key}", value)
        git(self.root, "config", "core.autocrlf", "false")
        (self.root / "docs").mkdir()
        (self.root / "handoff.md").write_bytes(HANDOFF.replace("\n", "\r\n").encode("utf-8"))
        self.write("handoff-歷史.md", "# 歷史\n\n> 用搜尋的\n\n## 舊的\n- 很久以前\n")
        self.write("docs/map.config.json", '{"cockpit": "甲-駕駛艙"}')
        self.write("ok.py", "print('好')")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "init")
        git(self.root, "remote", "add", "origin", str(self.tmp / "far.git"))
        git(self.root, "push", "-qu", "origin", "main")
        self.cockpit = self.vault / settings.NOTES / "甲-駕駛艙.md"
        self.cockpit.parent.mkdir(parents=True)
        self.cockpit.write_bytes(COCKPIT.encode("utf-8"))
        self.project = settings.Project(
            self.root, ["python ok.py"], vault=self.vault, phone=self.tmp / "沒有手機"
        )
        for target, value in ((settings, self.tmp / "logs"),):
            patcher = mock.patch.object(target, "LOGS", value)
            patcher.start()
            self.addCleanup(patcher.stop)
        private = mock.patch.object(safety, "is_private", lambda root: True)
        private.start()
        self.addCleanup(private.stop)
        self.logged: list[str] = []

    def write(self, name: str, text: str) -> None:
        """寫一個專案裡的檔。"""
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))

    def run_flow(self, text: str = GOOD, **options: object) -> str:
        """跑一次收工，回傳印出來的字。"""
        said: list[str] = []
        flow.wrap_up(
            self.project,
            summary.parse(text),
            flow.Options(**options),
            said.append,
            self.logged.append,
        )
        return "\n".join(said)

    def snapshot(self) -> tuple:
        """專案和駕駛艙現在的樣子。"""
        files = {
            path: path.read_bytes()
            for base in (self.root, self.vault)
            for path in base.rglob("*")
            if path.is_file() and ".git" not in path.parts
        }
        return files, git(self.root, "rev-parse", "HEAD"), git(self.root, "diff", "--cached")

    def assert_stops(self, reason: str, text: str = GOOD, **options: object) -> None:
        """要停下、說對原因，而且什麼都沒動到。"""
        before = self.snapshot()
        with self.assertRaises(StopError) as caught:
            self.run_flow(text, **options)
        self.assertIn(reason, str(caught.exception))
        self.assertEqual(before, self.snapshot())

    def test_summary_goes_to_the_right_places(self) -> None:
        """每一段都放對位置，沒指定的檔不提交，換行不變。"""
        self.write("別人的.txt", "不要放")
        said = self.run_flow(push=True)
        raw = (self.root / "handoff.md").read_bytes()
        text = raw.decode("utf-8").replace("\r\n", "\n")
        history = (self.root / "handoff-歷史.md").read_text(encoding="utf-8")
        self.assertEqual(raw.count(b"\n"), raw.count(b"\r\n"))
        self.assertIn("## ❌ 失敗／待修\n- 登出還會當掉\n\n", text)
        self.assertNotIn("等外部回覆", text)
        self.assertIn("- 等硬體到貨", text)
        self.assertIn("（修好登入）", text)
        self.assertLess(history.index("修好登入"), history.index("## 舊的"))
        self.assertIn("- 已解決：等外部回覆標註規則\n  - 12-20 問過一次", history)
        message = git(self.root, "log", "-1", "--format=%B")
        self.assertTrue(message.startswith("fix(login): 修好登入\n"))
        self.assertIn("Co-Authored-By: Claude <bot@example.com>", message)
        self.assertIn("沒放的 1 個", said)
        self.assertEqual(
            git(self.root, "rev-parse", "HEAD"), git(self.root, "rev-parse", "origin/main")
        )
        cockpit = self.cockpit.read_text(encoding="utf-8")
        self.assertLess(cockpit.index("乙"), cockpit.index("修好登入"))
        self.assertLess(cockpit.index("修好登入"), cockpit.index("---"))

    def test_failed_check_writes_nothing(self) -> None:
        """檢查沒過就什麼都不寫。"""
        self.project.checks.append("python 沒有這支.py")
        self.assert_stops("檢查沒過")

    def test_banned_files(self) -> None:
        """機密檔、模型、資料集、太大的檔都擋。"""
        cases = {".env": "x", "data/a.txt": "x", "m.onnx": "x", "a.db-wal": "x", "k.pem": "x"}
        cases["big.txt"] = "x" * (settings.MAX_BYTES + 1)
        for name, body in cases.items():
            with self.subTest(name):
                self.write(name, body)
                self.assert_stops("不能提交", everything=True)
                (self.root / name).unlink()

    def test_nested_data_folder_is_code(self) -> None:
        """遊戲模組的 resources/data 是程式碼，不能誤擋。"""
        self.write("src/main/resources/data/mod/recipe.json", "{}")
        self.assertIn("提交 ", self.run_flow(everything=True))

    def test_secret_and_personal_data(self) -> None:
        """金鑰、email、手機、身分證字號不進 GitHub，訊息也不能印出內容。"""
        cases = {
            "金鑰": "KEY = 'gh" + "p_" + "a1" * 18 + "'",
            "email": "someone" + "@" + "gmail.com",
            "手機": "0912" + "-345-678",
            "身分證": "A1" + "23456789",
        }
        for reason, body in cases.items():
            with self.subTest(reason):
                self.write("a.txt", body)
                self.assert_stops(reason, everything=True)

    def test_git_colours_cannot_hide_a_secret(self) -> None:
        """使用者的 git 設了顏色或別的比對工具時，照樣查得到金鑰。"""
        git(self.root, "config", "color.ui", "always")
        git(self.root, "config", "diff.external", "echo")
        self.write("ok.py", "print('好')\nKEY = 'gh" + "p_" + "a1" * 18 + "'\n")
        self.assert_stops("金鑰", everything=True)

    def test_secrets_in_files_git_cannot_compare(self) -> None:
        """git 當成二進位的檔、UTF-16 的檔、檔名像萬用字元的檔，都查得到金鑰。"""
        secret = "KEY = 'gh" + "p_" + "a1" * 18 + "'\n"
        cases = {
            "b.txt": b"1\0\n" + secret.encode(),
            "a.ps1": secret.encode("utf-16"),
            "[b].txt": secret.encode(),
        }
        self.write("b.txt", "1\n")
        git(self.root, "add", "b.txt")
        git(self.root, "commit", "-qm", "b")
        for name, data in cases.items():
            with self.subTest(name):
                (self.root / name).write_bytes(data)
                self.assert_stops("金鑰", everything=True)
                (self.root / name).unlink()
                git(self.root, "checkout", "-q", "b.txt")
        (self.root / ".git/info/attributes").write_text("*.txt -diff\n", encoding="utf-8")
        self.write("b.txt", secret)
        self.assert_stops("金鑰", everything=True)

    def listing(self) -> Path:
        """只有「王小明」的名單。"""
        entry = {"len": 3, "sha256": hashlib.sha256("王小明".encode()).hexdigest()}
        path = self.tmp / "names.json"
        path.write_text(json.dumps({"entries": [entry]}), encoding="utf-8")
        return path

    def test_listed_name_is_blocked_everywhere(self) -> None:
        """名單上的名字不能進檔案，也不能進摘要。"""
        self.project.name_hashes = self.listing()
        self.write("a.txt", "謝謝王小明")
        self.assert_stops("名單", everything=True)
        (self.root / "a.txt").unlink()
        self.assert_stops("名單", GOOD.replace("登入修好了", "王小明說好"))
        self.project.name_ignore = [1]
        self.assertIn("會寫", self.run_flow(dry=True))

    def test_log_masks_secrets(self) -> None:
        """檢查印出金鑰時，紀錄檔要遮住。"""
        self.write("ok.py", "print('gh' + 'p_' + 'a1' * 18)")
        self.run_flow(dry=True)
        self.assertIn("已遮住", "\n".join(self.logged))
        self.assertNotIn("a1a1a1", "\n".join(self.logged))

    def test_map_failure_restores_files(self) -> None:
        """文件地圖沒過，寫過的檔要還原。"""
        self.write("scripts/doc_map.py", "import sys; print('有一份沒登記'); sys.exit(1)")
        self.assert_stops("有一份沒登記")

    def test_card_failure_does_not_block_commit(self) -> None:
        """雲端沒開時卡片做不出來，但照樣提交。"""
        self.write("scripts/doc_map.py", "import sys; sys.exit('--cards' in sys.argv)")
        said = self.run_flow()
        self.assertIn("卡片沒更新", said)
        self.assertIn("提交 ", said)

    def test_public_repo_is_not_pushed(self) -> None:
        """公開的 repo 不推。"""
        with mock.patch.object(safety, "is_private", lambda root: False):
            self.assert_stops("不是私有", push=True)

    def test_stops_when_remote_is_newer(self) -> None:
        """遠端有新提交時不硬推。"""
        other = self.tmp / "other"
        git(self.tmp, "clone", "-q", "far.git", "other")
        git(other, "config", "user.name", "o")
        git(other, "config", "user.email", "o@example.com")
        git(other, "commit", "-q", "--allow-empty", "-m", "n")
        git(other, "push", "-q")
        self.assert_stops("遠端比這台新")

    def test_offline_stops_only_when_there_is_something_to_compare(self) -> None:
        """有對應的遠端分支才需要連網；新開的分支離線也能提交。"""
        git(self.root, "remote", "set-url", "origin", "https://localhost:1/x.git")
        self.assert_stops("抓遠端沒有成功")
        git(self.root, "checkout", "-qb", "new")
        self.assertIn("提交 ", self.run_flow())

    def test_bad_summary(self) -> None:
        """格式不對、沒署名、對不到要解決的那一條，都停。"""
        head = "標題：fix(a): x\n署名：Claude <bot@example.com>\n"
        cases = {
            "找到 0 條": head + "## 解決\n- 等一個不存在的東西\n",
            "類型(範圍)": "標題：修好了\n署名：Claude <bot@example.com>\n## 完成\n- a\n",
            "署名": "標題：fix(a): x\n## 完成\n- a\n",
            "不認得": head + "## 亂寫\n- a\n",
        }
        for reason, text in cases.items():
            with self.subTest(reason):
                self.assert_stops(reason, text)

    def test_other_agents_work_is_respected(self) -> None:
        """別人認領任務時不能用 --all；暫存區有東西就停。"""
        self.write("docs/agent-tasks/t1.md", "---\nstatus: claimed\n---\n")
        self.assert_stops("正在做", everything=True)
        git(self.root, "add", "-A")
        self.assert_stops("暫存區")

    def test_dry_run_writes_nothing(self) -> None:
        """預覽不寫任何檔。"""
        before = self.snapshot()
        self.assertIn("會寫", self.run_flow(dry=True))
        self.assertEqual(before, self.snapshot())


if __name__ == "__main__":
    unittest.main()
