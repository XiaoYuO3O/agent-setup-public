"""建新專案各測試共用的假環境：假的家目錄、假的 Obsidian 庫。"""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / ".agents/skills"
sys.path.insert(0, str(SKILLS / "end-work/scripts"))
sys.path.insert(0, str(SKILLS / "init-project/scripts"))

from newproject import flow, publish, spec  # noqa: E402 - 要先加路徑
from wrapup import places, settings  # noqa: E402 - 同上
from wrapup.errors import StopError  # noqa: E402 - 同上

NAME = "測試專案"
SECRET = "KEY = 'gh" + "p_" + "a1" * 18 + "'\n"


def git(root: Path, *words: str) -> str:
    """跑一個 git 指令。"""
    done = subprocess.run(["git", *words], cwd=root, check=True, capture_output=True)
    return done.stdout.decode("utf-8").strip()


class NewProjectCase(unittest.TestCase):
    """假的家目錄、假的 Obsidian 庫，不會碰到真的檔案和 GitHub。"""

    def setUp(self) -> None:
        """建立假的環境。"""
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name).resolve()
        self.root, self.vault = self.tmp / "my-app", self.tmp / "vault"
        self.vault.mkdir()
        self.cockpit = self.vault / settings.NOTES / f"{NAME}-駕駛艙.md"
        self.notes = self.vault / settings.NOTES / f"{NAME}-地圖"
        self.book = self.tmp / "home/projects.json"
        self.obsidian = (self.vault, True)
        for target, name, value in (
            (places, "obsidian", lambda: self.obsidian),
            (settings, "HOME", self.book.parent),
            (settings, "LOGS", self.tmp / "home/紀錄"),
            (publish, "author_ready", lambda spec: None),
        ):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        author = {f"GIT_{x}_{y}": z for x in ("AUTHOR", "COMMITTER") for y, z in AUTHOR.items()}
        patcher = mock.patch.dict("os.environ", author)
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_flow(self, *traits: str, scale: str = "lightweight", **options: object) -> str:
        """跑一次，回傳印出來的字；附加項目的問題放在 self.problems。"""
        said: list[str] = []
        made = spec.Spec(NAME, "my-app", "幫老師點名", self.root, scale, frozenset(traits))
        given = flow.Options(**{"go": True, "owner": "someone", **options})
        self.problems = flow.create(made, given, said.append)
        return "\n".join(said)

    def write(self, name: str, text: str) -> None:
        """寫一個專案裡的檔。"""
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))

    def read(self, name: str) -> str:
        """讀一個專案裡的檔。"""
        return (self.root / name).read_text(encoding="utf-8")

    def assert_stops(self, reason: str, **options: object) -> None:
        """要停下，而且說對原因。"""
        with self.assertRaises(StopError) as caught:
            self.run_flow(**options)
        self.assertIn(reason, str(caught.exception))


AUTHOR = {"NAME": "t", "EMAIL": "t@example.com"}
