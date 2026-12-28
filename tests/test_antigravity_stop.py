"""AntiGravity 的 Hook 設定檔和收尾 Hook。"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from harness_case import REPO_ROOT, init_temp_git_repo, load_module  # noqa: E402 - 要先加路徑

harness_audit = load_module(
    "harness_audit", ".agents", "skills", "weekly-harness-review", "scripts", "harness_audit.py"
)


STARTER = REPO_ROOT / "templates" / "project-starter"
STOP_SCRIPT = STARTER / ".agents" / "hooks" / "stop_check.py"
DOCTOR = STARTER / "scripts" / "workspace_doctor.py"


class TestAntigravityStopHook(unittest.TestCase):
    def test_hooks_json_schema_and_script_paths(self) -> None:
        agents_dir = REPO_ROOT / "templates" / "project-starter" / ".agents"
        hooks_json = agents_dir / "hooks.json"
        data = json.loads(hooks_json.read_text(encoding="utf-8"))
        self.assertIsInstance(data, dict)

        pre_handlers = []
        stop_handlers = []
        for group in data.values():
            self.assertIsInstance(group, dict)
            if "PreToolUse" in group:
                self.assertIsInstance(group["PreToolUse"], list)
                for entry in group["PreToolUse"]:
                    self.assertIn("matcher", entry)
                    self.assertIsInstance(entry.get("hooks"), list)
                    pre_handlers.extend(entry["hooks"])
            if "Stop" in group:
                self.assertIsInstance(group["Stop"], list)
                for entry in group["Stop"]:
                    # AntiGravity Stop hook MUST be flat (no nested "hooks" wrapper)
                    self.assertNotIn("hooks", entry)
                    self.assertIn("command", entry)
                    stop_handlers.append(entry)

        self.assertGreaterEqual(len(pre_handlers), 1)
        self.assertGreaterEqual(len(stop_handlers), 1)
        for handler in pre_handlers + stop_handlers:
            cmd_parts = handler["command"].split()
            script_rel = cmd_parts[-1]
            self.assertTrue(script_rel.startswith("hooks/"), handler["command"])
            self.assertTrue((agents_dir / script_rel).is_file(), script_rel)

    def decide(self, root: Path, reason: str, active: bool = False) -> dict[str, str]:
        """讓收尾 Hook 檢查一個資料夾，回傳它的決定。"""
        proc = subprocess.run(
            [sys.executable, str(STOP_SCRIPT), "--root", str(root)],
            input=json.dumps({"continuationActive": active, "terminationReason": reason}),
            text=True,
            encoding="utf-8",
            errors="replace",
            capture_output=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout)

    def test_a_failing_check_continues_only_once(self) -> None:
        """檢查沒過就叫 Agent 繼續；已經叫過一次，或使用者自己取消，就放行。"""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "scripts").mkdir()
            (root / "scripts/check_dummy.py").write_text(
                "import sys\nprint('DELIBERATE_AG_DEFECT')\nsys.exit(1)\n", encoding="utf-8"
            )
            blocked = self.decide(root, "NO_TOOL_CALL")
            self.assertEqual(blocked["decision"], "continue")
            self.assertIn("DELIBERATE_AG_DEFECT", blocked["reason"])
            again = self.decide(root, "NO_TOOL_CALL", active=True)
            self.assertEqual(again["decision"], "allow")
            self.assertEqual(self.decide(root, "USER_CANCELED")["decision"], "allow")

    def test_unsaved_work_does_not_block(self) -> None:
        """只是有還沒提交的改動，不能擋。"""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "wip-ag-repo"
            (repo / "scripts").mkdir(parents=True)
            init_temp_git_repo(repo)
            (repo / "scripts/workspace_doctor.py").write_bytes(DOCTOR.read_bytes())
            (repo / "README.md").write_text("# v1\n", encoding="utf-8")
            for words in (["add", "-A"], ["commit", "-m", "init"]):
                subprocess.run(["git", *words], cwd=repo, check=True, capture_output=True)
            (repo / "README.md").write_text("# v2 wip\n", encoding="utf-8")
            self.assertEqual(self.decide(repo, "NO_TOOL_CALL")["decision"], "allow")

    def test_harness_audit_checks_antigravity_hooks(self) -> None:
        # Clean repo templates must pass with zero FAIL/WARN
        ok_findings = harness_audit.audit_harness_files(REPO_ROOT)
        self.assertFalse(
            [f for f in ok_findings if f["level"] in {"FAIL", "WARN"}],
            ok_findings,
        )
        ok_cats = {f["category"] for f in ok_findings}
        self.assertIn("hooks_json", ok_cats)
        self.assertIn("stop_hook", ok_cats)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            hooks_dir = root / ".agents" / "hooks"
            hooks_dir.mkdir(parents=True)
            (root / ".agents" / "hooks.json").write_text("{broken json", encoding="utf-8")
            (hooks_dir / "stop_check.py").write_text("print('allow')\n", encoding="utf-8")

            bad_findings = harness_audit.audit_harness_files(root)
            fails = [f for f in bad_findings if f["level"] == "FAIL"]
            fail_cats = {f["category"] for f in fails}
            self.assertIn("hooks_json", fail_cats, bad_findings)
            self.assertIn("stop_hook", fail_cats, bad_findings)


if __name__ == "__main__":
    unittest.main()
