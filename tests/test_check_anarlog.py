#!/usr/bin/env python3
"""Unit tests for 19-anarlog skill structure and check_anarlog.py (H7 closure)."""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILL_DIR = REPO_ROOT / ".agents" / "skills" / "19-anarlog"
CHECK_ANARLOG = SKILL_DIR / "scripts" / "check_anarlog.py"
CHECK_SKILLS = REPO_ROOT / "scripts" / "check_skills.py"

os.environ.setdefault("PYTHONIOENCODING", "utf-8")


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


check_anarlog = _load("skill_check_anarlog", CHECK_ANARLOG)
check_skills = _load("repo_check_skills_for_anarlog", CHECK_SKILLS)


def _doctor_json(ready: bool, **database) -> str:
    """Upstream shape of `anarlog --json doctor` stdout (apps/cli/src/commands/doctor.rs)."""
    db = {"path": "/x/app.db", "exists": True, "opened_read_only": True, "schema_ready": True, "error": None}
    db.update(database)
    data = {"cli_version": "2.0.1", "ready": ready, "database": db}
    return json.dumps({"schema_version": "1", "command": "doctor", "data": data})


def _error_json(code: str) -> str:
    """Upstream shape of CLI errors, printed to stderr (apps/cli/src/error.rs, main.rs)."""
    return json.dumps({"schema_version": "1", "error": {"code": code, "message": "m", "exit_code": 1}})


# Stand-in CLI run as a real subprocess. Like Clap, it exits 2 with JSON on stderr for wrong arguments.
FAKE_CLI = """import json, os, sys
args = sys.argv[1:]
if args == ["--version"]:
    print("anarlog 2.0.1")
    raise SystemExit(0)
if args != json.loads(os.environ["FAKE_EXPECT_ARGS"]):
    sys.stderr.write(json.dumps({"error": {"code": "invalid_arguments"}}))
    raise SystemExit(2)
sys.stdout.write(os.environ["FAKE_STDOUT"])
sys.stderr.write(os.environ["FAKE_STDERR"])
raise SystemExit(int(os.environ["FAKE_EXIT"]))
"""


def _write_fake_cli(folder: Path) -> Path:
    (folder / "fake_cli.py").write_text(FAKE_CLI, encoding="utf-8")
    if os.name == "nt":
        wrapper = folder / "anarlog.cmd"
        wrapper.write_text(f'@"{sys.executable}" "%~dp0fake_cli.py" %*\n', encoding="utf-8")
    else:
        wrapper = folder / "anarlog"
        wrapper.write_text(
            f'#!/bin/sh\nexec "{sys.executable}" "$(dirname "$0")/fake_cli.py" "$@"\n', encoding="utf-8"
        )
        wrapper.chmod(0o755)
    return wrapper


class TestCheckAnarlog(unittest.TestCase):
    def test_parse_doctor_output_table(self) -> None:
        parse = check_anarlog.parse_doctor_output
        cases = [
            ("ready", (_doctor_json(True), 0), (True, None)),
            ("ready but nonzero exit", (_doctor_json(True), 1), (False, "nonzero_exit")),
            (
                "database file missing",
                (_doctor_json(False, exists=False, opened_read_only=False, schema_ready=False), 1),
                (False, "database_missing"),
            ),
            (
                "database cannot be opened",
                (_doctor_json(False, opened_read_only=False, schema_ready=False), 1),
                (False, "database_open_failed"),
            ),
            ("schema mismatch", (_doctor_json(False, schema_ready=False), 1), (False, "schema_not_ready")),
            ("not ready without details", ('{"data": {"ready": false}}', 1), (False, "not_ready")),
            ("empty, exit 0", ("", 0), (False, "empty_output")),
            ("empty, nonzero", ("", 1), (False, "nonzero_exit")),
            ("list", ("[]", 0), (False, "invalid_json")),
            ("null", ("null", 0), (False, "invalid_json")),
            ("ready is a string", ('{"ready": "true"}', 0), (False, "unknown_status")),
            ("data is a list", ('{"data": []}', 0), (False, "unknown_status")),
            ("error on stderr", ("", 1, _error_json("operation_failed")), (False, "operation_failed")),
            (
                "warning before stderr JSON",
                ("", 2, "warning: x\n" + _error_json("invalid_arguments")),
                (False, "invalid_arguments"),
            ),
            ("stderr is plain text", ("", 1, "error: {broken"), (False, "nonzero_exit")),
        ]
        for name, args, expected in cases:
            with self.subTest(name):
                self.assertEqual(parse(*args), expected)

    def _run_fake(self, expect, stdout="", stderr="", exit_code=0, extra=()):
        with tempfile.TemporaryDirectory(prefix="test_anarlog_cli_") as tmp_dir:
            env = {
                "FAKE_EXPECT_ARGS": json.dumps(expect),
                "FAKE_STDOUT": stdout,
                "FAKE_STDERR": stderr,
                "FAKE_EXIT": str(exit_code),
            }
            buf = io.StringIO()
            with (
                mock.patch.dict(os.environ, env),
                mock.patch.object(check_anarlog, "detect_mcp_configs", return_value=[]),
                contextlib.redirect_stdout(buf),
            ):
                code = check_anarlog.main(["--json", "--binary", str(_write_fake_cli(Path(tmp_dir))), *extra])
        return code, json.loads(buf.getvalue())

    def test_end_to_end_with_fake_cli(self) -> None:
        code, rep = self._run_fake(["--json", "doctor"], stdout=_doctor_json(True))
        self.assertEqual((code, rep["doctor_ready"], rep["doctor_error"]), (0, True, None))
        self.assertEqual(rep["cli_version"], "anarlog 2.0.1")

        missing = _doctor_json(
            False, path="/secret/app.db", exists=False, opened_read_only=False,
            schema_ready=False, error="cannot open /secret/app.db",
        )
        code, rep = self._run_fake(
            ["--db-path", "custom.db", "--json", "doctor"],
            stdout=missing, exit_code=1, extra=("--db-path", "custom.db"),
        )
        self.assertEqual((code, rep["doctor_error"]), (1, "database_missing"))
        self.assertNotIn("secret", json.dumps(rep))

        code, rep = self._run_fake(["--json", "doctor"], stderr=_error_json("operation_failed"), exit_code=1)
        self.assertEqual((code, rep["doctor_error"]), (1, "operation_failed"))

    def test_run_cmd_decoding_timeout_and_missing_program(self) -> None:
        # Invalid byte 0xFF must be replaced, not crash decoding or fall back to the system codepage.
        script = "import sys; sys.stdout.buffer.write('\u6703\u8b70'.encode('utf-8') + b'\\xff')"
        res = check_anarlog.run_cmd([sys.executable, "-c", script])
        self.assertEqual((res["returncode"], res["stdout"]), (0, "\u6703\u8b70\ufffd"))

        res = check_anarlog.run_cmd([sys.executable, "-c", "import time; time.sleep(20)"], timeout=1)
        self.assertTrue(res.get("timeout"))

        res = check_anarlog.run_cmd([str(REPO_ROOT / "no-such-program")])
        self.assertEqual(res["returncode"], -1)
        self.assertFalse(res.get("timeout"))

    def test_find_anarlog_binary(self) -> None:
        find = check_anarlog.find_anarlog_binary
        with tempfile.TemporaryDirectory(prefix="test_anarlog_bin_") as tmp_dir:
            tmp = Path(tmp_dir)
            exe = tmp / "Anarlog" / "bin" / "anarlog.exe"
            exe.parent.mkdir(parents=True)
            exe.write_bytes(b"")
            self.assertEqual(find(str(exe)), str(exe))
            self.assertIsNone(find(str(tmp / "missing.exe")))
            self.assertIsNone(find(str(tmp)))

            flatpak = {"anarlog-cli": "/usr/bin/anarlog-cli"}
            with mock.patch.object(check_anarlog.shutil, "which", side_effect=flatpak.get):
                self.assertEqual(find(), "/usr/bin/anarlog-cli")

            with (
                mock.patch.object(check_anarlog.shutil, "which", return_value=None),
                mock.patch.object(check_anarlog.sys, "platform", "win32"),
                mock.patch.dict(os.environ, {"LOCALAPPDATA": tmp_dir}),
            ):
                self.assertEqual(find(), str(exe))

    def test_detect_mcp_configs_malformed_shapes(self) -> None:
        shapes = {
            "root is a list": "[]",
            "mcpServers is a list": '{"mcpServers": []}',
            "mcpServers is null": '{"mcpServers": null}',
            "server entry is a string": '{"mcpServers": {"anarlog": "x"}}',
        }
        with tempfile.TemporaryDirectory(prefix="test_anarlog_shape_") as tmp_dir:
            cfg = Path(tmp_dir) / "cfg.json"
            self.assertEqual(check_anarlog.detect_mcp_configs([cfg]), [])
            for name, text in shapes.items():
                with self.subTest(name):
                    cfg.write_text(text, encoding="utf-8")
                    res = check_anarlog.detect_mcp_configs([cfg])
                    self.assertEqual(res, [{"file": str(cfg), "configured": False, "servers": []}])

    def test_cli_self_test_passes(self) -> None:
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        proc = subprocess.run(
            [sys.executable, "-X", "utf8", str(CHECK_ANARLOG), "--self-test"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            timeout=30,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stdout + proc.stderr)
        self.assertIn("[PASS]", proc.stdout)

    def test_diagnose_missing_binary(self) -> None:
        buf = io.StringIO()
        with (
            mock.patch.object(check_anarlog, "find_anarlog_binary", return_value=None),
            mock.patch.object(check_anarlog, "detect_mcp_configs", return_value=[]),
            contextlib.redirect_stdout(buf),
        ):
            code = check_anarlog.main(["--json"])
        self.assertEqual(code, 1)
        payload = json.loads(buf.getvalue())
        self.assertFalse(payload["cli_installed"])
        self.assertFalse(payload["doctor_ready"])
        self.assertIsNone(payload["binary_path"])

    def test_diagnose_ready_nested_data(self) -> None:
        def fake_run(cmd, timeout=15):
            if "--version" in cmd:
                return {"returncode": 0, "stdout": "anarlog 2.0.1", "stderr": ""}
            if "doctor" in cmd:
                return {
                    "returncode": 0,
                    "stdout": json.dumps(
                        {"schema_version": 1, "command": "doctor", "data": {"ready": True}}
                    ),
                    "stderr": "",
                }
            raise AssertionError(f"unexpected command: {cmd}")

        buf = io.StringIO()
        with (
            mock.patch.object(check_anarlog, "find_anarlog_binary", return_value="/usr/local/bin/anarlog"),
            mock.patch.object(check_anarlog, "run_cmd", side_effect=fake_run),
            mock.patch.object(check_anarlog, "detect_mcp_configs", return_value=[]),
            contextlib.redirect_stdout(buf),
        ):
            code = check_anarlog.main(["--json"])
        self.assertEqual(code, 0)
        payload = json.loads(buf.getvalue())
        self.assertTrue(payload["cli_installed"])
        self.assertTrue(payload["doctor_ready"])
        self.assertEqual(payload["cli_version"], "anarlog 2.0.1")
        self.assertIsNone(payload["doctor_error"])

    def test_diagnose_doctor_not_ready_and_db_path_forwarding(self) -> None:
        seen_cmds = []

        def fake_run(cmd, timeout=15):
            seen_cmds.append(list(cmd))
            if "--version" in cmd:
                return {"returncode": 0, "stdout": "anarlog 2.0.1", "stderr": ""}
            if "doctor" in cmd:
                return {
                    "returncode": 1,
                    "stdout": _doctor_json(False, exists=False, opened_read_only=False, schema_ready=False),
                    "stderr": "",
                }
            raise AssertionError(f"unexpected command: {cmd}")

        buf = io.StringIO()
        with (
            mock.patch.object(check_anarlog, "find_anarlog_binary", return_value="/usr/local/bin/anarlog"),
            mock.patch.object(check_anarlog, "run_cmd", side_effect=fake_run),
            mock.patch.object(check_anarlog, "detect_mcp_configs", return_value=[]),
            contextlib.redirect_stdout(buf),
        ):
            code = check_anarlog.main(["--json", "--db-path", "C:/data/app.db"])
        self.assertEqual(code, 1)
        payload = json.loads(buf.getvalue())
        self.assertFalse(payload["doctor_ready"])
        self.assertEqual(payload["doctor_error"], "database_missing")
        self.assertTrue(
            any("--db-path" in cmd and "C:/data/app.db" in cmd and "doctor" in cmd for cmd in seen_cmds),
            msg=f"db-path not forwarded: {seen_cmds}",
        )

    def test_diagnose_invalid_json_and_timeout(self) -> None:
        def fake_invalid(cmd, timeout=15):
            if "--version" in cmd:
                return {"returncode": 0, "stdout": "anarlog 2.0.1", "stderr": ""}
            return {"returncode": 1, "stdout": "{not-json", "stderr": ""}

        with (
            mock.patch.object(check_anarlog, "find_anarlog_binary", return_value="/bin/anarlog"),
            mock.patch.object(check_anarlog, "run_cmd", side_effect=fake_invalid),
            mock.patch.object(check_anarlog, "detect_mcp_configs", return_value=[]),
        ):
            rep_bad = check_anarlog.diagnose()
        self.assertFalse(rep_bad["doctor_ready"])
        self.assertEqual(rep_bad["doctor_error"], "invalid_json")

        def fake_timeout(cmd, timeout=15):
            if "--version" in cmd:
                return {"returncode": 0, "stdout": "anarlog 2.0.1", "stderr": ""}
            return {"returncode": -1, "stdout": "", "stderr": "timeout", "timeout": True}

        with (
            mock.patch.object(check_anarlog, "find_anarlog_binary", return_value="/bin/anarlog"),
            mock.patch.object(check_anarlog, "run_cmd", side_effect=fake_timeout),
            mock.patch.object(check_anarlog, "detect_mcp_configs", return_value=[]),
        ):
            rep_timeout = check_anarlog.diagnose()
        self.assertFalse(rep_timeout["doctor_ready"])
        self.assertEqual(rep_timeout["doctor_error"], "timeout")

    def test_detect_mcp_configs_bom_and_invalid_json(self) -> None:
        with tempfile.TemporaryDirectory(prefix="test_anarlog_mcp_") as tmp_dir:
            tmp = Path(tmp_dir)
            bom_cfg = tmp / "bom.json"
            bom_cfg.write_bytes(
                b"\xef\xbb\xbf"
                + json.dumps(
                    {"mcpServers": {"anarlog": {"command": "anarlog", "args": ["mcp"]}}}
                ).encode("utf-8")
            )
            clean_cfg = tmp / "clean.json"
            clean_cfg.write_text(
                json.dumps({"mcpServers": {"context7": {"command": "npx", "args": []}}}),
                encoding="utf-8",
            )
            broken_cfg = tmp / "broken.json"
            broken_cfg.write_text("{broken json", encoding="utf-8")

            res = check_anarlog.detect_mcp_configs([bom_cfg, clean_cfg, broken_cfg])
            self.assertEqual(len(res), 3)
            self.assertTrue(res[0]["configured"])
            self.assertEqual(res[0]["servers"], ["anarlog"])
            self.assertFalse(res[1]["configured"])
            self.assertEqual(res[1]["servers"], [])
            self.assertFalse(res[2]["configured"])
            self.assertEqual(res[2]["error"], "invalid_json")

    def test_detect_mcp_configs_matches_name_or_command_only(self) -> None:
        cases = {
            "server name": ("my-anarlog", {"command": "run.sh"}, True),
            "command name": ("meetings", {"command": "anarlog-cli", "args": ["mcp"]}, True),
            "windows command path": ("meetings", {"command": "C:\\bin\\Anarlog.exe"}, True),
            "path only in args": ("fs", {"command": "npx", "args": ["C:/notes/anarlog-export"]}, False),
            "parent folder only": ("fs", {"command": "/opt/anarlog/node"}, False),
            "no command": ("remote", {"url": "https://example.com"}, False),
        }
        with tempfile.TemporaryDirectory(prefix="test_anarlog_match_") as tmp_dir:
            cfg = Path(tmp_dir) / "cfg.json"
            for name, (key, server, expected) in cases.items():
                with self.subTest(name):
                    cfg.write_text(json.dumps({"mcpServers": {key: server}}), encoding="utf-8")
                    res = check_anarlog.detect_mcp_configs([cfg])
                    self.assertEqual(res[0]["servers"], [key] if expected else [])

    def test_report_states_mcp_scan_scope(self) -> None:
        for argv in (["--json"], []):
            buf = io.StringIO()
            with (
                mock.patch.object(check_anarlog, "find_anarlog_binary", return_value=None),
                mock.patch.object(check_anarlog, "detect_mcp_configs", return_value=[]),
                contextlib.redirect_stdout(buf),
            ):
                check_anarlog.main(argv)
            self.assertIn(check_anarlog.MCP_SCAN_SCOPE, buf.getvalue())

    def test_platform_notes(self) -> None:
        win_note = check_anarlog.platform_note("Windows", "AMD64")
        intel_note = check_anarlog.platform_note("Darwin", "x86_64")
        arm_note = check_anarlog.platform_note("Darwin", "arm64")

        self.assertIn("AVX2", win_note)
        self.assertIn("17-media-transcribe", win_note)
        self.assertIn("whisper-local", intel_note)
        self.assertIn("Metal", arm_note)
        self.assertNotEqual(win_note, intel_note)
        self.assertNotEqual(intel_note, arm_note)

    def test_skill_structure_and_files(self) -> None:
        expected = [
            SKILL_DIR / "SKILL.md",
            SKILL_DIR / "NOTICE.md",
            SKILL_DIR / "references" / "cli-mcp.md",
            SKILL_DIR / "references" / "setup-errors.md",
            SKILL_DIR / "scripts" / "check_anarlog.py",
        ]
        for fp in expected:
            self.assertTrue(fp.is_file(), msg=f"missing expected skill file: {fp}")
        defects = check_skills.check_skills_dir(REPO_ROOT / ".agents" / "skills")
        self.assertEqual(defects, [], msg=f"H2 defects: {defects}")


if __name__ == "__main__":
    unittest.main()
