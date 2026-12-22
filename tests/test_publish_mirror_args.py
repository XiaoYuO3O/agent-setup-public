#!/usr/bin/env python3
"""publish_public_mirror.py 的參數防呆（不建快照、不連網）。

`--dry-run` 是凍結驗收條件裡寫死的指令（specs/project-kickoff-需求.md 硬檢核 3），
必須能被解析；它和 `--apply` 互斥，同時給要在做任何事之前就以 argparse 錯誤（Exit 2）停下。
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "publish_public_mirror.py"


def run(*args: str) -> subprocess.CompletedProcess:
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True, encoding="utf-8", errors="replace", env=env, timeout=60,
    )


class TestPublishMirrorArgs(unittest.TestCase):
    def test_help_lists_dry_run(self) -> None:
        r = run("--help")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("--dry-run", r.stdout)

    def test_dry_run_and_apply_are_mutually_exclusive(self) -> None:
        # 保險：萬一互斥被改壞，--apply 也只會對不存在的來源與本機假目標動作，碰不到真的公開庫
        with tempfile.TemporaryDirectory() as tmp:
            r = run("--dry-run", "--apply",
                    "--source", str(Path(tmp) / "no-such-source"),
                    "--target-url", str(Path(tmp) / "no-such-remote.git"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("not allowed with argument", r.stderr)


if __name__ == "__main__":
    unittest.main()
