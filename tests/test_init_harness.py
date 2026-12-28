"""把門禁裝進專案。"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from harness_case import REPO_ROOT, load_module  # noqa: E402 - 要先加路徑

init_project_harness = load_module("init_project_harness", "scripts", "init_project_harness.py")


class TestInitProjectHarness(unittest.TestCase):
    def test_dry_run_install_no_overwrite_and_os_python_adapt(self) -> None:
        script = REPO_ROOT / "scripts" / "init_project_harness.py"
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "demo-proj"
            # 1) --dry-run on non-existent dir must NOT create files
            p_dry = subprocess.run(
                [sys.executable, str(script), "--target", str(target), "--dry-run", "--json"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            self.assertEqual(p_dry.returncode, 0, p_dry.stderr)
            self.assertFalse(target.exists())
            dry_data = json.loads(p_dry.stdout)
            for req in init_project_harness.MANDATORY_HARNESS_FILES:
                self.assertIn(req, dry_data["would_create"])

            # 2) Pre-existing ANTIGRAVITY.md must NEVER be overwritten
            target.mkdir(parents=True)
            (target / "ANTIGRAVITY.md").write_text("# CUSTOM\n", encoding="utf-8")

            p_run = subprocess.run(
                [
                    sys.executable,
                    str(script),
                    "--target",
                    str(target),
                    "--scale",
                    "lightweight",
                    "--python-cmd",
                    "python3",
                    "--json",
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            self.assertEqual(p_run.returncode, 0, p_run.stdout + p_run.stderr)
            run_data = json.loads(p_run.stdout)
            self.assertTrue(run_data["verify_passed"])
            self.assertIn("ANTIGRAVITY.md", run_data["skipped"])
            self.assertEqual((target / "ANTIGRAVITY.md").read_text(encoding="utf-8"), "# CUSTOM\n")

            for req in init_project_harness.MANDATORY_HARNESS_FILES:
                self.assertTrue((target / req).is_file(), req)
            self.assertEqual(
                init_project_harness.verify_project_harness(target, scale="lightweight"), []
            )

            # Verify python3 adaptation in both hook JSON files
            claude_cfg = json.loads(
                (target / ".claude" / "settings.json").read_text(encoding="utf-8")
            )
            self.assertTrue(
                claude_cfg["hooks"]["Stop"][0]["hooks"][0]["command"].startswith("python3 ")
            )
            ag_cfg = json.loads((target / ".agents" / "hooks.json").read_text(encoding="utf-8"))
            self.assertTrue(
                ag_cfg["safety-guard"]["PreToolUse"][0]["hooks"][0]["command"].startswith(
                    "python3 "
                )
            )
            self.assertTrue(
                ag_cfg["stop-verification"]["Stop"][0]["command"].startswith("python3 ")
            )

    def test_verify_only_catches_missing_and_broken_harness(self) -> None:
        script = REPO_ROOT / "scripts" / "init_project_harness.py"
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "existing-proj"
            target.mkdir()

            # 1) Empty dir -> verify-only fails & lists all 6 mandatory files
            p_empty = subprocess.run(
                [sys.executable, str(script), "--target", str(target), "--verify-only", "--json"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            self.assertEqual(p_empty.returncode, 1)
            empty_data = json.loads(p_empty.stdout)
            self.assertFalse(empty_data["passed"])
            for req in init_project_harness.MANDATORY_HARNESS_FILES:
                self.assertTrue(
                    any(req in d for d in empty_data["defects"]), (req, empty_data["defects"])
                )

            # 2) Backfill --harness-only, then break JSON & remove stop_check.py
            p_fill = subprocess.run(
                [sys.executable, str(script), "--target", str(target), "--harness-only"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            self.assertEqual(p_fill.returncode, 0, p_fill.stdout + p_fill.stderr)
            self.assertFalse((target / "ANTIGRAVITY.md").exists())

            (target / ".agents" / "hooks" / "stop_check.py").unlink()
            (target / ".claude" / "settings.json").write_text("{broken json", encoding="utf-8")

            p_bad = subprocess.run(
                [sys.executable, str(script), "--target", str(target), "--verify-only", "--json"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            self.assertEqual(p_bad.returncode, 1)
            bad_data = json.loads(p_bad.stdout)
            msgs = "\n".join(bad_data["defects"])
            self.assertIn(".agents/hooks/stop_check.py", msgs)
            self.assertIn(".claude/settings.json", msgs)

    def test_full_kb_loop_mcp_flags(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "full-kb-proj"
            tpl = REPO_ROOT / "templates" / "project-starter"
            report = init_project_harness.install_project_files(
                target_dir=target,
                template_dir=tpl,
                scale="full",
                with_kb=True,
                with_loop=True,
                with_mcp=True,
            )
            for rel in (
                "specs/規格.md",
                ".claude/agents/rubric-reviewer.md",
                ".claude/rules/readonly-assets.md",
                "scripts/run_loop.py",
                ".mcp.example.json",
            ):
                self.assertTrue((target / rel).is_file(), (rel, report))
            for dname in ("Clipping", "創作庫", "知識庫"):
                self.assertTrue((target / dname).is_dir(), dname)
            self.assertEqual(
                init_project_harness.verify_project_harness(target, scale="full", with_kb=True),
                [],
            )


if __name__ == "__main__":
    unittest.main()
