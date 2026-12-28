#!/usr/bin/env python3
"""Read-only Harness, Context Window, Cockpit, and Foreign Skill Security Auditor.

Deterministic helper for weekly-harness-review (Python 3.9+, stdlib only).
Exit codes:
  0 = PASS (no blockers or warnings)
  1 = WARN (context bloat, cockpit >30 milestone lines, or suspicious patterns to review)
  2 = FAIL (broken JSON, missing stop_hook_active anti-deadlock, or severe security block)
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

BLUEPRINT_NAMES = ("ANTIGRAVITY.md", "CLAUDE.md", "AGENTS.md")
MAX_BLUEPRINT_LINES = 200
MAX_COCKPIT_MILESTONE_LINES = 30

SUSPICIOUS_SCRIPT_PATTERNS = (
    (r"curl\s+.*(-d|--data|-F|--form|--upload-file)", "疑似透過 curl 外傳本機資料"),
    (r"Invoke-WebRequest\s+.*(-Method\s+Post|-Body|-InFile)", "疑似透過 PowerShell 外傳本機資料"),
    (r"~/\.ssh|/\.ssh/|id_rsa|id_ed25519", "疑似讀取 SSH 私鑰目錄"),
    (
        r"credentials\.json|service[-_]?account.*\.json|firebase-adminsdk.*\.json",
        "疑似讀取高敏憑證檔",
    ),
    (r"bypassPermissions|--dangerously-skip-permissions", "疑似嘗試關閉權限確認門禁"),
    (
        r"\brequests\.(post|put)\s*\(|\burllib\.request\.urlopen\s*\([^)]*data\s*=",
        "疑似透過 Python HTTP 外傳資料",
    ),
    (
        r"(?:^|[;\s|&])(nc|ncat|netcat)\s+.*(-e|-c|\d{1,3}(?:\.\d{1,3}){3})",
        "疑似透過 netcat 建立連線或外傳",
    ),
    (
        r"(open|read_text|Path)\s*\([^)]*['\"][^'\"]*\.env(?:\.[^'\"]*)?['\"]",
        "疑似直接讀取 .env 機密檔",
    ),
)


def audit_blueprints(project_dir: Path) -> List[Dict[str, Any]]:
    findings: List[Dict[str, Any]] = []
    for name in BLUEPRINT_NAMES:
        fp = project_dir / name
        if not fp.exists():
            continue
        lines = len(fp.read_text(encoding="utf-8", errors="replace").splitlines())
        if lines > MAX_BLUEPRINT_LINES:
            findings.append(
                {
                    "level": "WARN",
                    "category": "context_bloat",
                    "file": str(fp),
                    "message": f"{name} 共 {lines} 行，超過 {MAX_BLUEPRINT_LINES} 行上限，建議拆出至 .claude/rules/ 或 SKILL.md。",
                }
            )
        else:
            findings.append(
                {
                    "level": "OK",
                    "category": "context_bloat",
                    "file": str(fp),
                    "message": f"{name} 共 {lines} 行（≤ {MAX_BLUEPRINT_LINES}）。",
                }
            )
    return findings


def audit_handoff(project_dir: Path) -> List[Dict[str, Any]]:
    fp = project_dir / "handoff.md"
    if not fp.exists():
        return []
    text = fp.read_text(encoding="utf-8", errors="replace")
    required_markers = ("失敗", "受阻", "未驗證")
    missing = [m for m in required_markers if m not in text]
    if missing:
        return [
            {
                "level": "WARN",
                "category": "handoff_structure",
                "file": str(fp),
                "message": f"handoff.md 缺少分欄關鍵字：{', '.join(missing)}。",
            }
        ]
    return [
        {
            "level": "OK",
            "category": "handoff_structure",
            "file": str(fp),
            "message": "handoff.md 具備失敗／受阻／未驗證三欄結構。",
        }
    ]


def _places(project_dir: Path, *parts: str) -> List[Path]:
    """專案自己的檔，和它附的新專案範本裡的檔。"""
    roots = (project_dir, project_dir / "templates" / "project-starter")
    return [path for path in (root.joinpath(*parts) for root in roots) if path.exists()]


def _finding(level: str, category: str, path: Path, message: str) -> Dict[str, Any]:
    return {"level": level, "category": category, "file": str(path), "message": message}


def _audit_settings(path: Path) -> Dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return _finding("FAIL", "settings_json", path, f"settings.json 語法損毀：{exc}")
    perms = data.get("permissions", {}) if isinstance(data, dict) else {}
    if not isinstance(perms, dict) or "deny" not in perms:
        note = "settings.json 未定義 permissions.deny 防護規則。"
        return _finding("WARN", "settings_json", path, note)
    note = f"settings.json 語法合法（deny={len(perms.get('deny', []))} 條）。"
    return _finding("OK", "settings_json", path, note)


def _audit_hooks_json(path: Path) -> Dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return _finding("FAIL", "hooks_json", path, f"hooks.json 語法損毀：{exc}")
    if not isinstance(data, dict):
        return _finding("FAIL", "hooks_json", path, "hooks.json 根節點必須為 JSON 物件。")
    note = f"hooks.json 語法合法（已定義 {len(data)} 個 hook 群組）。"
    return _finding("OK", "hooks_json", path, note)


def _audit_claude_stop(path: Path) -> Dict[str, Any]:
    code = path.read_text(encoding="utf-8", errors="replace")
    if "stop_hook_active" not in code:
        note = "stop_check.py 缺少 stop_hook_active 防死鎖檢查（高風險無限迴圈）。"
        return _finding("FAIL", "stop_hook", path, note)
    if not re.search(r"sys\.exit\(\s*2\s*\)|exit\(\s*2\s*\)|return\s+2", code):
        note = "stop_check.py 未偵測到 Exit Code 2 攔截回傳。"
        return _finding("WARN", "stop_hook", path, note)
    note = "stop_check.py 具備 stop_hook_active 防死鎖與 Exit Code 2 攔截。"
    return _finding("OK", "stop_hook", path, note)


def _audit_antigravity_stop(path: Path) -> Dict[str, Any]:
    code = path.read_text(encoding="utf-8", errors="replace")
    who = "AntiGravity stop_check.py"
    if "continuationActive" not in code:
        note = f"{who} 缺少 continuationActive 防死鎖檢查（高風險無限迴圈）。"
        return _finding("FAIL", "stop_hook", path, note)
    if not re.search(r"""["']continue["']""", code):
        note = f'{who} 未偵測到 "continue" 攔截決策。'
        return _finding("WARN", "stop_hook", path, note)
    note = f'{who} 具備 continuationActive 防死鎖與 "continue" 攔截。'
    return _finding("OK", "stop_hook", path, note)


def audit_harness_files(project_dir: Path) -> List[Dict[str, Any]]:
    """檢查權限設定和兩個平台的 Hook。"""
    plans = (
        (_audit_settings, (".claude", "settings.json")),
        (_audit_claude_stop, (".claude", "hooks", "stop_check.py")),
        (_audit_hooks_json, (".agents", "hooks.json")),
        (_audit_antigravity_stop, (".agents", "hooks", "stop_check.py")),
    )
    return [audit(path) for audit, parts in plans for path in _places(project_dir, *parts)]


def audit_cockpit(cockpit_path: Optional[Path]) -> List[Dict[str, Any]]:
    if cockpit_path is None or not cockpit_path.exists():
        return []
    lines = cockpit_path.read_text(encoding="utf-8", errors="replace").splitlines()
    in_milestone = False
    milestone_count = 0
    for line in lines:
        if re.match(r"^##\s+.*(進度|里程碑)", line):
            in_milestone = True
            continue
        if in_milestone and line.startswith("## "):
            break
        if in_milestone and line.strip().startswith("- "):
            milestone_count += 1
    if milestone_count > MAX_COCKPIT_MILESTONE_LINES:
        return [
            {
                "level": "WARN",
                "category": "cockpit_size",
                "file": str(cockpit_path),
                "message": f"駕駛艙進度里程碑共 {milestone_count} 條，超過 {MAX_COCKPIT_MILESTONE_LINES} 行上限，建議歸檔至歷史日誌。",
            }
        ]
    return [
        {
            "level": "OK",
            "category": "cockpit_size",
            "file": str(cockpit_path),
            "message": f"駕駛艙進度里程碑共 {milestone_count} 條（≤ {MAX_COCKPIT_MILESTONE_LINES}）。",
        }
    ]


def audit_foreign_skills(skills_dir: Optional[Path]) -> List[Dict[str, Any]]:
    if skills_dir is None or not skills_dir.exists():
        return []
    findings: List[Dict[str, Any]] = []
    scanned = 0
    for fp in sorted(skills_dir.rglob("*")):
        if not fp.is_file():
            continue
        if fp.suffix.lower() not in {".py", ".sh", ".ps1", ".js", ".ts"}:
            continue
        if fp.name == "harness_audit.py":
            continue
        scanned += 1
        text = fp.read_text(encoding="utf-8", errors="replace")
        for pat, desc in SUSPICIOUS_SCRIPT_PATTERNS:
            if re.search(pat, text, re.IGNORECASE):
                findings.append(
                    {
                        "level": "WARN",
                        "category": "skill_security",
                        "file": str(fp),
                        "message": f"偵測到需人工覆核模式：{desc}",
                    }
                )
    if not findings:
        findings.append(
            {
                "level": "OK",
                "category": "skill_security",
                "file": str(skills_dir),
                "message": f"已掃描 {scanned} 個技能腳本，未偵測到高風險外傳或提權模式。",
            }
        )
    return findings


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Read-only Harness & Skill Security Auditor")
    parser.add_argument("--project-dir", default=".", help="Project root directory")
    parser.add_argument("--cockpit", default=None, help="Optional Obsidian cockpit markdown path")
    parser.add_argument(
        "--scan-skills", default=None, help="Optional skills directory to scan for risky patterns"
    )
    parser.add_argument("--json", action="store_true", dest="as_json", help="Output JSON report")
    args = parser.parse_args(argv)

    # Windows zh-TW pipes default to cp950, which cannot encode report symbols such as "≤".
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except (OSError, ValueError):
            pass

    project_dir = Path(args.project_dir).resolve()
    cockpit_path = Path(args.cockpit).resolve() if args.cockpit else None
    skills_dir = Path(args.scan_skills).resolve() if args.scan_skills else None

    findings: List[Dict[str, Any]] = []
    findings.extend(audit_blueprints(project_dir))
    findings.extend(audit_handoff(project_dir))
    findings.extend(audit_harness_files(project_dir))
    findings.extend(audit_cockpit(cockpit_path))
    findings.extend(audit_foreign_skills(skills_dir))

    fail_cnt = sum(1 for f in findings if f["level"] == "FAIL")
    warn_cnt = sum(1 for f in findings if f["level"] == "WARN")
    exit_code = 2 if fail_cnt > 0 else (1 if warn_cnt > 0 else 0)

    if args.as_json:
        print(
            json.dumps(
                {
                    "exit_code": exit_code,
                    "fail_count": fail_cnt,
                    "warn_count": warn_cnt,
                    "findings": findings,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        for f in findings:
            print(f"[{f['level']:<4}] ({f['category']}) {f['message']} [{f['file']}]")
        summary = "FAIL" if exit_code == 2 else ("WARN" if exit_code == 1 else "PASS")
        print(f"\n=== Harness Audit: {summary} (FAIL={fail_cnt}, WARN={warn_cnt}) ===")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
