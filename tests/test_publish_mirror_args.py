#!/usr/bin/env python3
"""publish_public_mirror.py 的參數防呆與排除清單（不連網）。

`--dry-run` 是凍結驗收條件裡寫死的指令（specs/project-kickoff-需求.md 硬檢核 3），
必須能被解析；它和 `--apply` 互斥，同時給要在做任何事之前就以 argparse 錯誤（Exit 2）停下。
"""

from __future__ import annotations

import importlib.util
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

    def test_internal_task_cards_are_excluded_at_any_depth(self) -> None:
        spec = importlib.util.spec_from_file_location("publish_mirror_for_test", SCRIPT)
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        with tempfile.TemporaryDirectory() as tmp:
            src, dst = Path(tmp) / "src", Path(tmp) / "dst"
            dst.mkdir()
            for rel in ("docs/agent-tasks/card.md", "docs/guide.md", "specs/a.md", "handoff.md",
                        "pkg/__pycache__/x.pyc", "pkg/docs/agent-tasks/keep.md", "README.md"):
                (src / rel).parent.mkdir(parents=True, exist_ok=True)
                (src / rel).write_text("x", encoding="utf-8")
            copied, excluded = mod.copy_clean_tree(src, dst)
            left = sorted(p.relative_to(dst).as_posix() for p in dst.rglob("*") if p.is_file())
        self.assertEqual(left, ["README.md", "docs/guide.md", "pkg/docs/agent-tasks/keep.md"])
        self.assertEqual(copied, 3)
        self.assertEqual(sorted(excluded), ["docs/agent-tasks", "handoff.md", "specs"])

    def test_wrapup_package_is_shipped_but_private_project_list_is_not(self) -> None:
        """收工套件一定要進公開快照，私人的專案清單一定不能。"""
        spec = importlib.util.spec_from_file_location("publish_mirror_for_wrapup_test", SCRIPT)
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        private = ".agents/skills/end-work/projects.json"
        with tempfile.TemporaryDirectory() as tmp:
            src, dst = Path(tmp) / "src", Path(tmp) / "dst"
            dst.mkdir()
            for rel in [*mod.REQUIRED_REL_PATHS, private]:
                (src / rel).parent.mkdir(parents=True, exist_ok=True)
                (src / rel).write_text("x", encoding="utf-8")
            mod.copy_clean_tree(src, dst)
            self.assertEqual(mod.find_missing_required(dst), [])
            self.assertFalse((dst / private).exists())
            (dst / mod.REQUIRED_REL_PATHS[0]).unlink()
            self.assertEqual(mod.find_missing_required(dst), [mod.REQUIRED_REL_PATHS[0]])
        for rel in mod.REQUIRED_REL_PATHS:
            self.assertTrue((REPO_ROOT / rel).is_file(), rel)

    def test_private_document_map_files_are_not_copied(self) -> None:
        spec = importlib.util.spec_from_file_location("publish_mirror_for_map_test", SCRIPT)
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        private = ["handoff-歷史.md", "docs/MAP.md", "docs/MAP.svg", "docs/map.config.json",
                   "docs/archive/old.md", "scripts/doc_map.py", "tests/test_doc_map.py"]
        with tempfile.TemporaryDirectory() as tmp:
            src, dst = Path(tmp) / "src", Path(tmp) / "dst"
            dst.mkdir()
            for rel in [*private, "README.md"]:
                (src / rel).parent.mkdir(parents=True, exist_ok=True)
                (src / rel).write_text("x", encoding="utf-8")
            mod.copy_clean_tree(src, dst)
            left = sorted(p.relative_to(dst).as_posix() for p in dst.rglob("*") if p.is_file())
        self.assertEqual(left, ["README.md"])


if __name__ == "__main__":
    unittest.main()
