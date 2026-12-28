"""環境檢查：NotebookLM 連線、換電腦用的工具盤點。"""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

from harness_case import load_module  # noqa: E402 - 要先加路徑

check_nlm = load_module(
    "check_nlm", ".agents", "skills", "01-notebooklm", "scripts", "check_nlm.py"
)
audit_env = load_module("audit_env", ".agents", "skills", "bootstrap-pc", "scripts", "audit_env.py")


class TestCheckNlm(unittest.TestCase):
    def test_detect_mcp_configs_handles_valid_bom_broken_and_missing_server(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_home = Path(tmp)
            ag_cfg = fake_home / ".gemini" / "antigravity" / "mcp_config.json"
            ag_cfg.parent.mkdir(parents=True)
            ag_cfg.write_text(
                json.dumps(
                    {
                        "mcpServers": {
                            "gemini-notebook-mcp": {"command": "notebooklm-mcp", "args": []}
                        }
                    }
                ),
                encoding="utf-8",
            )

            gem_cfg = fake_home / ".gemini" / "config" / "mcp_config.json"
            gem_cfg.parent.mkdir(parents=True)
            gem_cfg.write_text(
                json.dumps(
                    {
                        "mcpServers": {
                            "context7": {"command": "npx", "args": ["@upstash/context7-mcp"]}
                        }
                    }
                ),
                encoding="utf-8-sig",
            )

            claude_cfg = fake_home / ".claude.json"
            claude_cfg.write_text("{broken json", encoding="utf-8")

            with mock.patch.object(check_nlm.Path, "home", return_value=fake_home):
                results = check_nlm.detect_mcp_configs()

            by_name = {Path(r["file"]).name + ":" + Path(r["file"]).parent.name: r for r in results}
            self.assertTrue(by_name["mcp_config.json:antigravity"]["configured"])
            self.assertEqual(
                by_name["mcp_config.json:antigravity"]["servers"], ["gemini-notebook-mcp"]
            )
            self.assertFalse(by_name["mcp_config.json:config"]["configured"])
            self.assertEqual(by_name[".claude.json:" + fake_home.name]["error"], "invalid_json")

    def test_diagnose_and_main_json_states(self) -> None:
        with (
            mock.patch.object(check_nlm.shutil, "which", side_effect=lambda c: f"/bin/{c}"),
            mock.patch.object(check_nlm, "detect_mcp_configs", return_value=[]),
        ):
            # Case 1: valid auth -> Exit 0
            with mock.patch.object(
                check_nlm,
                "run_cmd",
                side_effect=[
                    {"returncode": 0, "stdout": "0.16.10", "stderr": ""},
                    {"returncode": 0, "stdout": "ok", "stderr": ""},
                ],
            ):
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    rc = check_nlm.main(["--json"])
                self.assertEqual(rc, 0)
                rep = json.loads(buf.getvalue())
                self.assertTrue(rep["nlm_installed"])
                self.assertTrue(rep["auth_valid"])
                self.assertFalse(rep["auth_timeout"])

            # Case 2: timeout -> Exit 1 with auth_timeout=True
            with mock.patch.object(
                check_nlm,
                "run_cmd",
                side_effect=[
                    {"returncode": 0, "stdout": "0.16.10", "stderr": ""},
                    {"returncode": -1, "stdout": "", "stderr": "timeout", "timeout": True},
                ],
            ):
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    rc = check_nlm.main(["--json"])
                self.assertEqual(rc, 1)
                rep = json.loads(buf.getvalue())
                self.assertFalse(rep["auth_valid"])
                self.assertTrue(rep["auth_timeout"])

        # Case 3: nlm missing -> Exit 1
        with (
            mock.patch.object(check_nlm.shutil, "which", return_value=None),
            mock.patch.object(check_nlm, "detect_mcp_configs", return_value=[]),
        ):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = check_nlm.main(["--json"])
            self.assertEqual(rc, 1)
            rep = json.loads(buf.getvalue())
            self.assertFalse(rep["nlm_installed"])


class TestAuditEnv(unittest.TestCase):
    def test_probe_tool_found_missing_and_exception(self) -> None:
        with mock.patch.object(audit_env.shutil, "which", return_value=None):
            self.assertEqual(
                audit_env.probe_tool(["nonexistent", "--version"]),
                {"installed": False, "version": None},
            )

        fake_proc = mock.MagicMock(stdout="git version 2.47.0\n", stderr="")
        with (
            mock.patch.object(audit_env.shutil, "which", return_value="/usr/bin/git"),
            mock.patch.object(audit_env.subprocess, "run", return_value=fake_proc),
        ):
            res = audit_env.probe_tool(["git", "--version"])
            self.assertTrue(res["installed"])
            self.assertEqual(res["version"], "git version 2.47.0")

        with (
            mock.patch.object(audit_env.shutil, "which", return_value="/usr/bin/npm"),
            mock.patch.object(audit_env.subprocess, "run", side_effect=OSError("boom")),
        ):
            res = audit_env.probe_tool(["npm", "--version"])
            self.assertEqual(res, {"installed": True, "version": "installed"})

    def test_probe_obsidian_paths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_exe = Path(tmp) / "Obsidian.exe"
            fake_exe.write_text("", encoding="utf-8")
            with mock.patch.object(
                audit_env,
                "obsidian_app_candidates",
                return_value=[Path(tmp) / "nope.exe", fake_exe],
            ):
                res = audit_env.probe_obsidian()
                self.assertTrue(res["installed"])
                self.assertIn("Obsidian.exe", res["version"])

            with (
                mock.patch.object(
                    audit_env, "obsidian_app_candidates", return_value=[Path(tmp) / "nope.exe"]
                ),
                mock.patch.object(audit_env.shutil, "which", return_value=None),
            ):
                self.assertEqual(audit_env.probe_obsidian(), {"installed": False, "version": None})

    def test_collect_audit_python_version_threshold(self) -> None:
        with (
            mock.patch.object(
                audit_env, "probe_tool", return_value={"installed": True, "version": "mock 1.0"}
            ),
            mock.patch.object(
                audit_env, "probe_obsidian", return_value={"installed": False, "version": None}
            ),
            mock.patch.object(audit_env, "check_python_package", return_value=True),
        ):
            with mock.patch.object(audit_env.sys, "version_info", (3, 9, 6, "final", 0)):
                rep_old = audit_env.collect_audit()
                self.assertFalse(rep_old["core"]["python3"]["meets_min"])
                self.assertIn("python3", rep_old["missing_core"])

            with mock.patch.object(audit_env.sys, "version_info", (3, 12, 6, "final", 0)):
                rep_ok = audit_env.collect_audit()
                self.assertTrue(rep_ok["core"]["python3"]["meets_min"])
                self.assertNotIn("python3", rep_ok["missing_core"])


if __name__ == "__main__":
    unittest.main()
