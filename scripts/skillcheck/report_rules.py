"""規則檔長度、README 清單、範本必要檔。"""

from __future__ import annotations

import hashlib
import json
import py_compile
import re
import tempfile
from pathlib import Path

MAX_SKILL_LINES = 500


MAX_RULE_LINES = 200


IGNORE_DIR_NAMES = {"synced", ".trash", "__pycache__", ".git", ".pytest_cache"}


IGNORE_FILE_NAMES = {".DS_Store", "Thumbs.db"}


README_SKILL_ROW_RE = re.compile(r"^\|\s*[^|]+\|\s*`([a-z0-9][a-z0-9\-_]*)`\s*\|", re.MULTILINE)


def default_global_rule_files() -> list[Path]:
    home = Path.home()
    return [
        home / ".gemini" / "GEMINI.md",
        home / ".claude" / "CLAUDE.md",
        home / ".agents" / "AGENTS.md",
        home / ".codex" / "AGENTS.md",
        home / ".config" / "opencode" / "AGENTS.md",
    ]


def check_global_rules(rule_files: list[Path]) -> list[str]:
    """H4: Verify all 5 global rule files exist, are identical, and each <= 200 lines."""
    defects: list[str] = []
    baseline_text: str | None = None
    baseline_path: Path | None = None

    for fpath in rule_files:
        if not fpath.is_file():
            defects.append(f"H4: 全域規則檔不存在：{fpath}")
            continue
        raw = fpath.read_text(encoding="utf-8").replace("\r\n", "\n")
        line_count = len(raw.splitlines())
        if line_count > MAX_RULE_LINES:
            defects.append(
                f"H4: 全域規則檔 {fpath} 共 {line_count} 行，超過官方建議上限 {MAX_RULE_LINES} 行。"
            )
        if baseline_text is None:
            baseline_text = raw
            baseline_path = fpath
        elif raw != baseline_text:
            defects.append(f"H4: 全域規則檔 {fpath} 與 {baseline_path} 內容飄移不一致。")

    return defects


def check_readme_skills(root: Path) -> list[str]:
    """H5: Verify README.md skill table matches .agents/skills/ bidirectionally."""
    defects: list[str] = []
    readme = root / "README.md"
    skills_dir = root / ".agents" / "skills"
    if not readme.is_file():
        return [f"H5: 找不到 README.md：{readme}"]
    if not skills_dir.is_dir():
        return [f"H5: 找不到 .agents/skills：{skills_dir}"]

    actual = {p.name for p in skills_dir.iterdir() if p.is_dir() and p.name not in IGNORE_DIR_NAMES}
    text = readme.read_text(encoding="utf-8")
    listed = set(README_SKILL_ROW_RE.findall(text))

    missing_in_readme = sorted(actual - listed)
    ghost_in_readme = sorted(listed - actual)

    if missing_in_readme:
        defects.append(f"H5: README.md 技能總表遺漏以下技能：{', '.join(missing_in_readme)}")
    if ghost_in_readme:
        defects.append(f"H5: README.md 技能總表列出了不存在的技能：{', '.join(ghost_in_readme)}")
    return defects


def check_templates_and_scripts(root: Path) -> list[str]:
    """H6a: Validate JSON syntax and Python compilation across scripts/, templates/, .agents/skills/."""
    defects: list[str] = []
    scan_dirs = [root / "scripts", root / "templates", root / ".agents" / "skills", root / "tests"]

    with tempfile.TemporaryDirectory(prefix="pycompile_check_") as tmp_dir:
        tmp_path = Path(tmp_dir)
        for d in scan_dirs:
            if not d.is_dir():
                continue
            for fpath in sorted(d.rglob("*")):
                if not fpath.is_file():
                    continue
                if any(part in IGNORE_DIR_NAMES for part in fpath.parts):
                    continue
                if fpath.suffix.lower() == ".json":
                    try:
                        json.loads(fpath.read_text(encoding="utf-8"))
                    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                        defects.append(
                            f"H6: JSON 語法錯誤 {fpath.relative_to(root).as_posix()}：{exc}"
                        )
                elif fpath.suffix.lower() == ".py":
                    try:
                        out_pyc = tmp_path / (hashlib.md5(str(fpath).encode()).hexdigest() + ".pyc")
                        py_compile.compile(str(fpath), cfile=str(out_pyc), doraise=True)
                    except py_compile.PyCompileError as exc:
                        defects.append(
                            f"H6: Python 語法錯誤 {fpath.relative_to(root).as_posix()}：{exc}"
                        )
    return defects
