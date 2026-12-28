"""收尾 Hook：沒過就擋，而且不會卡死。"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from harness_case import REPO_ROOT, init_temp_git_repo, load_module  # noqa: E402 - 要先加路徑

stop_check = load_module(
    "stop_check", "templates", "project-starter", ".claude", "hooks", "stop_check.py"
)


class TestStopHook(unittest.TestCase):
    def test_stop_hook_pass_block_and_anti_deadlock(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # 1. Passing command -> exit 0
            code, err = stop_check.run_stop_checks(
                project_root=root,
                event={"stop_hook_active": False},
                custom_commands=[[sys.executable, "-c", "print('ok')"]],
            )
            self.assertEqual(code, 0)
            self.assertEqual(err, "")

            # 2. Failing command with stop_hook_active=False -> exit 2 + stderr message
            code, err = stop_check.run_stop_checks(
                project_root=root,
                event={"stop_hook_active": False},
                custom_commands=[
                    [sys.executable, "-c", "import sys; print('missing rubric'); sys.exit(1)"]
                ],
            )
            self.assertEqual(code, 2)
            self.assertIn("[STOP HOOK 攔截]", err)
            self.assertIn("missing rubric", err)

            # 3. Failing command with stop_hook_active=True -> MUST exit 0 (anti-deadlock!)
            code, err = stop_check.run_stop_checks(
                project_root=root,
                event={"stop_hook_active": True},
                custom_commands=[[sys.executable, "-c", "import sys; sys.exit(1)"]],
            )
            self.assertEqual(code, 0)
            self.assertEqual(err, "")

    def test_stop_hook_cli_stdin_subprocess(self) -> None:
        hook_script = (
            REPO_ROOT / "templates" / "project-starter" / ".claude" / "hooks" / "stop_check.py"
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Create an intentionally failing check_dummy.py under scripts/
            scripts_dir = root / "scripts"
            scripts_dir.mkdir()
            (scripts_dir / "check_dummy.py").write_text(
                "import sys\nprint('DELIBERATE_DEFECT')\nsys.exit(1)\n", encoding="utf-8"
            )

            # First stop attempt -> blocked with exit code 2
            p_block = subprocess.run(
                [sys.executable, str(hook_script), "--root", str(root)],
                input=json.dumps({"stop_hook_active": False}),
                text=True,
                encoding="utf-8",
                errors="replace",
                capture_output=True,
            )
            self.assertEqual(p_block.returncode, 2)
            self.assertIn("DELIBERATE_DEFECT", p_block.stderr)

            # Second stop attempt (stop_hook_active=True) -> allowed with exit code 0
            p_allow = subprocess.run(
                [sys.executable, str(hook_script), "--root", str(root)],
                input=json.dumps({"stop_hook_active": True}),
                text=True,
                encoding="utf-8",
                errors="replace",
                capture_output=True,
            )
            self.assertEqual(p_allow.returncode, 0)

    def test_stop_hook_does_not_false_block_uncommitted_warning(self) -> None:
        hook_script = (
            REPO_ROOT / "templates" / "project-starter" / ".claude" / "hooks" / "stop_check.py"
        )
        doctor_src = REPO_ROOT / "templates" / "project-starter" / "scripts" / "workspace_doctor.py"
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "wip-repo"
            repo.mkdir()
            init_temp_git_repo(repo)
            (repo / "scripts").mkdir()
            (repo / "scripts" / "workspace_doctor.py").write_text(
                doctor_src.read_text(encoding="utf-8"), encoding="utf-8"
            )
            (repo / "README.md").write_text("# v1\n", encoding="utf-8")
            subprocess.run(["git", "add", "-A"], cwd=repo, check=True, capture_output=True)
            subprocess.run(
                ["git", "commit", "-m", "init"], cwd=repo, check=True, capture_output=True
            )

            # Create an uncommitted WIP edit (warning exit=1, NOT a blocker)
            (repo / "README.md").write_text("# v2 uncommitted\n", encoding="utf-8")
            p_wip = subprocess.run(
                [sys.executable, str(hook_script), "--root", str(repo)],
                input=json.dumps({"stop_hook_active": False}),
                text=True,
                encoding="utf-8",
                errors="replace",
                capture_output=True,
            )
            self.assertEqual(p_wip.returncode, 0, p_wip.stderr)

            # Now stage credentials.json (true blocker exit=2) -> MUST block with exit 2
            (repo / "credentials.json").write_text("{}", encoding="utf-8")
            subprocess.run(
                ["git", "add", "-f", "credentials.json"], cwd=repo, check=True, capture_output=True
            )
            p_sec = subprocess.run(
                [sys.executable, str(hook_script), "--root", str(repo)],
                input=json.dumps({"stop_hook_active": False}),
                text=True,
                encoding="utf-8",
                errors="replace",
                capture_output=True,
            )
            self.assertEqual(p_sec.returncode, 2)
            self.assertIn("credentials.json", p_sec.stderr)


if __name__ == "__main__":
    unittest.main()
