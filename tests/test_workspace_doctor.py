"""工作區健檢。"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from harness_case import init_temp_git_repo, load_module  # noqa: E402 - 要先加路徑

workspace_doctor = load_module("workspace_doctor", "scripts", "workspace_doctor.py")


class TestWorkspaceDoctor(unittest.TestCase):
    def test_cloud_markers_stale_locks_and_tracked_env(self) -> None:
        # Cloud path markers
        self.assertIsNotNone(workspace_doctor.cloud_sync_marker(r"G:\我的雲端硬碟\Ai agent\demo"))
        self.assertIsNotNone(
            workspace_doctor.cloud_sync_marker(
                "/Users/demo/Library/CloudStorage/GoogleDrive-x/My Drive/repo"
            )
        )
        self.assertIsNotNone(workspace_doctor.cloud_sync_marker(r"C:\Users\USER\OneDrive\repo"))
        self.assertIsNone(workspace_doctor.cloud_sync_marker(r"C:\Users\USER\Projects\demo"))

        # Stale lock + tracked .env in temp git repo
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "local-repo"
            repo.mkdir()
            init_temp_git_repo(repo)
            (repo / "README.md").write_text("# hi\n", encoding="utf-8")
            subprocess.run(["git", "add", "README.md"], cwd=repo, check=True, capture_output=True)
            subprocess.run(
                ["git", "commit", "-m", "init"], cwd=repo, check=True, capture_output=True
            )

            # Clean repo passes offline
            rep_ok = workspace_doctor.run_doctor(repo, offline=True)
            self.assertEqual(rep_ok.exit_code, 0, rep_ok)

            # Stage tracked .env FIRST, then plant stale .lock (aged 120s) -> MUST return exit_code 2 (BLOCK)
            (repo / ".env").write_text("KEY=123\n", encoding="utf-8")
            subprocess.run(["git", "add", "-f", ".env"], cwd=repo, check=True, capture_output=True)

            lock_file = repo / ".git" / "index.lock"
            lock_file.write_text("stale", encoding="utf-8")
            old_ts = lock_file.stat().st_mtime - 120
            os.utime(lock_file, (old_ts, old_ts))

            rep_bad = workspace_doctor.run_doctor(repo, offline=True)
            self.assertEqual(rep_bad.exit_code, 2)
            self.assertTrue(any("鎖定檔" in b for b in rep_bad.block), rep_bad.block)
            self.assertTrue(any(".env" in b for b in rep_bad.block), rep_bad.block)


if __name__ == "__main__":
    unittest.main()
