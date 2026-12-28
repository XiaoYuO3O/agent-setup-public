"""三層知識庫檢查。"""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from harness_case import init_temp_git_repo, load_module  # noqa: E402 - 要先加路徑

check_kb = load_module("check_kb", "templates", "kb-vault", "check_kb.py")


class TestCheckKB(unittest.TestCase):
    def test_valid_kb_and_deliberate_corruption(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            init_temp_git_repo(vault)

            (vault / "Clipping").mkdir()
            (vault / "創作庫").mkdir()
            (vault / "知識庫" / "01-基礎").mkdir(parents=True)
            (vault / "Clipping" / "ep01.md").write_text("# EP01\n", encoding="utf-8")
            (vault / "創作庫" / ".gitkeep").write_text("", encoding="utf-8")
            (vault / "知識庫" / "01-基礎" / "總覽.md").write_text("# 總覽\n", encoding="utf-8")
            (vault / "知識庫" / "Log.md").write_text("# Log\n", encoding="utf-8")
            (vault / "知識庫" / "Index.md").write_text(
                "- [[知識庫/01-基礎/總覽]]\n- [[Clipping/ep01]]\n", encoding="utf-8"
            )
            subprocess.run(["git", "add", "-A"], cwd=vault, check=True, capture_output=True)
            subprocess.run(
                ["git", "commit", "-m", "init"], cwd=vault, check=True, capture_output=True
            )

            # Clean KB passes
            self.assertEqual(check_kb.check_kb_vault(vault), [])

            # Deliberate errors: modify read-only Clipping/ + broken link + orphan note + tracked .env
            (vault / "Clipping" / "ep01.md").write_text("# TAMPERED\n", encoding="utf-8")
            (vault / "知識庫" / "01-基礎" / "孤兒.md").write_text("# 孤兒\n", encoding="utf-8")
            (vault / "知識庫" / "Index.md").write_text(
                "- [[知識庫/01-基礎/總覽]]\n- [[知識庫/不存在的筆記]]\n", encoding="utf-8"
            )
            (vault / ".env").write_text("TOKEN=secret\n", encoding="utf-8")
            subprocess.run(["git", "add", "-f", ".env"], cwd=vault, check=True, capture_output=True)
            defects = check_kb.check_kb_vault(vault)
            self.assertTrue(any("K1:" in d and "唯讀目錄" in d for d in defects), defects)
            self.assertTrue(any("K3:" in d and "不存在的筆記" in d for d in defects), defects)
            self.assertTrue(any("K4:" in d and "孤兒.md" in d for d in defects), defects)
            self.assertTrue(any("K5:" in d and ".env" in d for d in defects), defects)


if __name__ == "__main__":
    unittest.main()
