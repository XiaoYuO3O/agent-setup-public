"""每個 SKILL.md 的格式和引用的檔。"""

from __future__ import annotations

import re
from pathlib import Path

from .report_rules import IGNORE_DIR_NAMES, MAX_SKILL_LINES

# Match backtick-wrapped references to local skill subfiles like `references/styles.md` or `scripts/build_pptx.py`
LOCAL_REF_RE = re.compile(r"`((?:references|scripts)/[A-Za-z0-9_.\-/]+)`")


# Match backtick-wrapped references into a sibling skill, e.g. `../11-workspace/scripts/check_scope.py`
SIBLING_REF_RE = re.compile(
    r"`\.\./([a-z0-9][a-z0-9\-_]*)/((?:references|scripts)/[A-Za-z0-9_.\-/]+)`"
)


def parse_frontmatter(text: str) -> tuple[dict[str, str] | None, str | None]:
    """Parse minimal YAML frontmatter supporting single-line and folded/literal multiline values."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None, "檔案開頭缺少 YAML frontmatter 起始標記 '---'"

    end_idx = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end_idx = i
            break
    if end_idx is None:
        return None, "YAML frontmatter 缺少結尾標記 '---'"

    data: dict[str, str] = {}
    current_key: str | None = None
    block_lines: list[str] = []

    def _flush() -> None:
        nonlocal current_key, block_lines
        if current_key is not None:
            data[current_key] = " ".join(s.strip() for s in block_lines if s.strip()).strip()
            current_key = None
            block_lines = []

    for raw in lines[1:end_idx]:
        if not raw.strip() and current_key is None:
            continue
        if current_key is not None and (raw.startswith(" ") or raw.startswith("\t")):
            block_lines.append(raw)
            continue
        _flush()
        if ":" not in raw:
            return None, f"YAML frontmatter 語法異常（無冒號）：{raw}"
        k, v = raw.split(":", 1)
        k = k.strip()
        v_stripped = v.strip()
        if v_stripped in (">-", ">", "|-", "|"):
            current_key = k
            block_lines = []
        else:
            if (v_stripped.startswith('"') and v_stripped.endswith('"')) or (
                v_stripped.startswith("'") and v_stripped.endswith("'")
            ):
                v_stripped = v_stripped[1:-1]
            data[k] = v_stripped
    _flush()
    return data, None


def _check_identity(folder: Path, fm: dict[str, str], seen_names: set[str]) -> list[str]:
    """名稱要有、和資料夾一致、不重複；說明不能空。"""
    where, defects = f"H2: {folder.name}/SKILL.md", []
    name = fm.get("name", "").strip()
    if not name:
        defects.append(f"{where} frontmatter 缺少 name 欄位。")
    elif name != folder.name:
        defects.append(f"{where} 的 name='{name}' 與資料夾名稱 '{folder.name}' 不一致。")
    elif name in seen_names:
        defects.append(f"H2: 偵測到重複的技能名稱 '{name}'。")
    else:
        seen_names.add(name)
    if not fm.get("description", "").strip():
        defects.append(f"{where} frontmatter 缺少非空 description 欄位。")
    return defects


def _check_references(folder: Path, text: str) -> list[str]:
    """SKILL.md 提到的檔都要存在，改名或搬走時才會發現。"""
    where, defects = f"H2: {folder.name}/SKILL.md", []
    has_scripts = (folder / "scripts").is_dir()
    for rel in (match.group(1) for match in LOCAL_REF_RE.finditer(text)):
        if "*" in rel or "<" in rel or (folder / rel).is_file():  # 例如 scripts/check_*.py
            continue
        if rel.startswith("references/"):
            defects.append(f"{where} 引用了不存在的本機附檔：{rel}")
        elif rel.startswith("scripts/") and has_scripts:
            defects.append(f"{where} 引用了不存在的技能腳本：{rel}")
    for match in SIBLING_REF_RE.finditer(text):
        sibling, rel = match.group(1), match.group(2)
        if "*" in rel or "<" in rel or (folder.parent / sibling / rel).is_file():
            continue
        defects.append(f"{where} 引用了不存在的同層技能附檔：../{sibling}/{rel}")
    return defects


def _check_one(folder: Path, seen_names: set[str]) -> list[str]:
    skill_md = folder / "SKILL.md"
    if not skill_md.is_file():
        return [f"H2: 技能資料夾 '{folder.name}' 缺少 SKILL.md。"]
    try:
        text = skill_md.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return [f"H2: 無法以 UTF-8 讀取 {folder.name}/SKILL.md：{exc}"]
    defects = []
    line_count = len(text.splitlines())
    if line_count > MAX_SKILL_LINES:
        defects.append(
            f"H2: {folder.name}/SKILL.md 共 {line_count} 行，"
            f"超過 Progressive Disclosure 上限 {MAX_SKILL_LINES} 行。"
        )
    fm, err = parse_frontmatter(text)
    if err or fm is None:
        return [*defects, f"H2: {folder.name}/SKILL.md {err}"]
    return defects + _check_identity(folder, fm, seen_names) + _check_references(folder, text)


def check_skills_dir(skills_dir: Path) -> list[str]:
    """H2: Verify all skills under skills_dir."""
    if not skills_dir.is_dir():
        return [f"H2: 找不到技能目錄：{skills_dir}"]
    folders = sorted(
        p for p in skills_dir.iterdir() if p.is_dir() and p.name not in IGNORE_DIR_NAMES
    )
    if not folders:
        return [f"H2: 技能目錄 {skills_dir} 內沒有任何技能資料夾。"]
    seen_names: set[str] = set()
    return [defect for folder in folders for defect in _check_one(folder, seen_names)]
