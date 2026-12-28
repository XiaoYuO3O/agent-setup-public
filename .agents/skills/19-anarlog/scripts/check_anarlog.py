#!/usr/bin/env python3
"""Cross-platform read-only Anarlog CLI/MCP diagnostic helper.

Python 3.9+, stdlib only. Works on Windows and macOS/Linux without touching
Anarlog's SQLite database directly or printing private meeting contents,
tokens, or credentials.

Exit codes:
  0 = CLI installed and doctor ready (or --self-test passed)
  1 = CLI missing or doctor not ready
  2 = --self-test failed
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


def run_cmd(cmd: List[str], timeout: int = 15) -> Dict[str, Any]:
    """Run a read-only CLI command safely with UTF-8 decoding."""
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=env,
            check=False,
        )
        return {
            "returncode": proc.returncode,
            "stdout": (proc.stdout or "").strip(),
            "stderr": (proc.stderr or "").strip(),
        }
    except subprocess.TimeoutExpired:
        return {"returncode": -1, "stdout": "", "stderr": "timeout", "timeout": True}
    except Exception as exc:
        return {"returncode": -1, "stdout": "", "stderr": str(exc)}


def _default_binary_candidates() -> List[Path]:
    home = Path.home()
    candidates: List[Path] = []
    if sys.platform == "win32":
        local_app_data = os.environ.get("LOCALAPPDATA")
        if local_app_data:
            candidates.append(Path(local_app_data) / "Anarlog" / "bin" / "anarlog.exe")
    else:
        candidates.append(home / ".local" / "bin" / "anarlog")
    return candidates


def find_anarlog_binary(explicit: Optional[str] = None) -> Optional[str]:
    """Locate anarlog / anarlog-cli executable without installing or modifying anything."""
    if explicit:
        explicit_path = Path(explicit)
        return str(explicit_path) if explicit_path.is_file() else None

    for name in ("anarlog", "anarlog-cli"):
        found = shutil.which(name)
        if found:
            return found

    for cand in _default_binary_candidates():
        if cand.is_file():
            return str(cand)
    return None


def _error_code(payload: Any) -> Optional[str]:
    """Return the CLI's machine-readable error.code (never the free-text message)."""
    err_obj = payload.get("error") if isinstance(payload, dict) else None
    if isinstance(err_obj, dict) and err_obj.get("code"):
        return str(err_obj["code"])[:64]
    return None


def _stderr_error_code(stderr: str) -> Optional[str]:
    """The CLI prints error JSON to stderr, possibly after plain-text warnings."""
    start = stderr.find("{")
    if start < 0:
        return None
    try:
        return _error_code(json.loads(stderr[start:]))
    except json.JSONDecodeError:
        return None


def _database_reason(data_obj: Any) -> str:
    """Map doctor's data.database flags to a fixed code; its error text may contain paths."""
    database = data_obj.get("database") if isinstance(data_obj, dict) else None
    if isinstance(database, dict):
        if database.get("exists") is False:
            return "database_missing"
        if database.get("opened_read_only") is False:
            return "database_open_failed"
        if database.get("schema_ready") is False:
            return "schema_not_ready"
    return "not_ready"


def parse_doctor_output(
    stdout: str, returncode: int, stderr: str = ""
) -> Tuple[bool, Optional[str]]:
    """Parse `anarlog --json doctor` output without leaking private payloads."""
    if not stdout:
        err_code = _stderr_error_code(stderr)
        if err_code:
            return (False, err_code)
        return (False, "nonzero_exit" if returncode != 0 else "empty_output")
    try:
        payload = json.loads(stdout)
    except json.JSONDecodeError:
        return (False, "invalid_json")

    if not isinstance(payload, dict):
        return (False, "invalid_json")

    err_code = _error_code(payload)
    data_obj = payload.get("data")
    ready_val: Optional[bool] = None
    if isinstance(payload.get("ready"), bool):
        ready_val = payload["ready"]
    elif isinstance(data_obj, dict) and isinstance(data_obj.get("ready"), bool):
        ready_val = data_obj["ready"]

    if ready_val is True and returncode == 0:
        return (True, None)
    if err_code:
        return (False, err_code)
    if ready_val is False:
        return (False, _database_reason(data_obj))
    if returncode != 0:
        return (False, "nonzero_exit")
    return (False, "unknown_status")


MCP_SCAN_SCOPE = (
    "只掃描 AntiGravity 全域、~/.claude.json 頂層與目前目錄 .mcp.json；"
    "不含 ~/.claude.json 的 projects 個別設定、Codex 與 OpenCode"
)


def detect_mcp_configs(candidates: Optional[List[Path]] = None) -> List[Dict[str, Any]]:
    """Inspect MCP config JSON files (read-only, BOM-safe) for anarlog entries.

    Matches the server name or the command's file name only. Arguments and parent
    folders are ignored: they may merely mention a path such as notes/anarlog-export.
    """
    if candidates is None:
        home = Path.home()
        candidates = [
            home / ".gemini" / "antigravity" / "mcp_config.json",
            home / ".gemini" / "config" / "mcp_config.json",
            home / ".claude.json",
            Path.cwd() / ".mcp.json",
        ]

    results: List[Dict[str, Any]] = []
    for fp in candidates:
        if not fp.exists():
            continue
        try:
            # utf-8-sig guards against BOM written by Windows PowerShell
            data = json.loads(fp.read_text(encoding="utf-8-sig", errors="replace"))
        except Exception:
            results.append({"file": str(fp), "configured": False, "error": "invalid_json"})
            continue

        servers = data.get("mcpServers", {}) if isinstance(data, dict) else {}
        found_keys: List[str] = []
        if isinstance(servers, dict):
            for key, cfg in servers.items():
                if not isinstance(cfg, dict):
                    continue
                command_name = str(cfg.get("command", "")).replace("\\", "/").rsplit("/", 1)[-1]
                if "anarlog" in key.lower() or "anarlog" in command_name.lower():
                    found_keys.append(str(key))
        results.append({"file": str(fp), "configured": bool(found_keys), "servers": found_keys})
    return results


def platform_note(os_name: str, arch: str) -> str:
    """Return dual-machine hardware capability guidance for Anarlog local Whisper."""
    norm_os = os_name.lower()
    norm_arch = arch.lower()
    if norm_os == "darwin" and norm_arch in ("x86_64", "i386", "amd64"):
        return "Intel Mac 不含內建 whisper-local，須接本機轉錄伺服器或外部 provider；離線影音轉錄建議用 17-media-transcribe。"
    if norm_os == "darwin" and norm_arch in ("arm64", "aarch64"):
        return "Apple Silicon 支援即時本機轉錄（Soniqo / Apple Speech）與 Metal Whisper 批次轉錄。"
    if norm_os == "windows":
        return "Windows 版為 Beta，內建 Whisper 走 CPU（AVX2）批次（無 CUDA）；長影片／.srt／RTX CUDA 請改用 17-media-transcribe。"
    return "Linux 版為 Beta，內建 Whisper 走 CPU（AVX2）批次；長影片／.srt／GPU 批次建議用 17-media-transcribe。"


def diagnose(
    binary: Optional[str] = None,
    db_path: Optional[str] = None,
    mcp_candidates: Optional[List[Path]] = None,
) -> Dict[str, Any]:
    """Run read-only readiness diagnostics without touching SQLite directly."""
    os_name = platform.system()
    arch = platform.machine()
    bin_path = find_anarlog_binary(binary)
    cli_version: Optional[str] = None
    doctor_ready = False
    doctor_error: Optional[str] = None

    if bin_path:
        ver_res = run_cmd([bin_path, "--version"])
        if ver_res.get("returncode") == 0 and ver_res.get("stdout"):
            cli_version = ver_res["stdout"].splitlines()[0][:80]

        doc_cmd = [bin_path]
        if db_path:
            doc_cmd.extend(["--db-path", db_path])
        doc_cmd.extend(["--json", "doctor"])
        doc_res = run_cmd(doc_cmd)
        if doc_res.get("timeout"):
            doctor_ready = False
            doctor_error = "timeout"
        else:
            doctor_ready, doctor_error = parse_doctor_output(
                doc_res.get("stdout", ""),
                int(doc_res.get("returncode", -1)),
                doc_res.get("stderr", ""),
            )

    return {
        "os": os_name,
        "arch": arch,
        "cli_installed": bool(bin_path),
        "binary_path": bin_path,
        "cli_version": cli_version,
        "doctor_ready": doctor_ready,
        "doctor_error": doctor_error,
        "platform_note": platform_note(os_name, arch),
        "mcp_configs": detect_mcp_configs(mcp_candidates),
        "mcp_scan_scope": MCP_SCAN_SCOPE,
    }


def run_self_test() -> int:
    """Offline self-test for parser, platform notes, and BOM-safe MCP config scanning."""
    failures: List[str] = []

    if parse_doctor_output('{"ready": true}', 0) != (True, None):
        failures.append("top-level ready=true failed")
    if parse_doctor_output('{"schema_version": 1, "data": {"ready": true}}', 0) != (True, None):
        failures.append("nested data.ready=true failed")
    if parse_doctor_output('{"ready": false}', 1) != (False, "not_ready"):
        failures.append("ready=false failed")
    missing_db = '{"data": {"ready": false, "database": {"exists": false}}}'
    if parse_doctor_output(missing_db, 1) != (False, "database_missing"):
        failures.append("data.database reason mapping failed")
    if parse_doctor_output("", 2, '{"error": {"code": "invalid_arguments"}}') != (False, "invalid_arguments"):
        failures.append("stderr error.code extraction failed")
    if parse_doctor_output("not json", 1) != (False, "invalid_json"):
        failures.append("invalid_json handling failed")

    if "whisper-local" not in platform_note("Darwin", "x86_64"):
        failures.append("Intel Mac platform note missing whisper-local caveat")
    if "Metal" not in platform_note("Darwin", "arm64"):
        failures.append("Apple Silicon platform note missing Metal note")
    if "AVX2" not in platform_note("Windows", "AMD64"):
        failures.append("Windows platform note missing AVX2 caveat")

    with tempfile.TemporaryDirectory(prefix="check_anarlog_selftest_") as tmp_dir:
        tmp = Path(tmp_dir)
        bom_cfg = tmp / "bom.json"
        bom_cfg.write_bytes(
            b"\xef\xbb\xbf"
            + json.dumps({"mcpServers": {"anarlog": {"command": "anarlog", "args": ["mcp"]}}}).encode("utf-8")
        )
        empty_cfg = tmp / "empty.json"
        empty_cfg.write_text(json.dumps({"mcpServers": {"other": {"command": "echo"}}}), encoding="utf-8")
        bad_cfg = tmp / "bad.json"
        bad_cfg.write_text("{broken", encoding="utf-8")

        res = detect_mcp_configs([bom_cfg, empty_cfg, bad_cfg])
        if len(res) != 3:
            failures.append(f"expected 3 mcp config results, got {len(res)}")
        else:
            if not res[0].get("configured"):
                failures.append("BOM config with anarlog should be configured=True")
            if res[1].get("configured"):
                failures.append("unrelated config should be configured=False")
            if res[2].get("error") != "invalid_json":
                failures.append("broken JSON should report error=invalid_json")

    if failures:
        for item in failures:
            print(f"[FAIL] {item}")
        return 2

    print("[PASS] check_anarlog.py self-test passed (all offline checks OK).")
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description="Cross-platform read-only Anarlog CLI/MCP diagnostic")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Output JSON")
    parser.add_argument("--binary", help="Explicit path to anarlog executable")
    parser.add_argument("--db-path", help="Optional custom Anarlog app.db path passed to doctor")
    parser.add_argument("--self-test", action="store_true", help="Run offline self-test")
    args = parser.parse_args(argv)

    if args.self_test:
        return run_self_test()

    rep = diagnose(binary=args.binary, db_path=args.db_path)
    if args.as_json:
        print(json.dumps(rep, ensure_ascii=False, indent=2))
    else:
        print(f"=== Anarlog Diagnostic ({rep['os']} / {rep['arch']}) ===")
        cli_status = f"OK ({rep['cli_version'] or rep['binary_path']})" if rep["cli_installed"] else "MISS"
        print(f"  anarlog CLI  : {cli_status}")
        if rep["cli_installed"]:
            doc_status = "PASS" if rep["doctor_ready"] else f"NOT_READY ({rep['doctor_error']})"
        else:
            doc_status = "SKIPPED (CLI missing)"
        print(f"  doctor       : {doc_status}")
        print(f"  note         : {rep['platform_note']}")
        for cfg in rep["mcp_configs"]:
            if cfg.get("error"):
                status = f"ERROR ({cfg['error']})"
            elif cfg.get("configured"):
                status = f"OK ({', '.join(cfg.get('servers', []))})"
            else:
                status = "NOT_CONFIGURED"
            print(f"  MCP config   : {cfg['file']} -> {status}")
        print(f"  MCP scope    : {rep['mcp_scan_scope']}")

    return 0 if (rep["cli_installed"] and rep["doctor_ready"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
