"""把技能改寫成網頁版能用的樣子。"""

from __future__ import annotations

import json
import re
from pathlib import Path

from .catalog import (
    CLOUD_ADAPTATION_NOTE,
    CLOUD_NAME_RE,
    EXCLUDED_SKILLS_REASON,
    MAX_GEMINI_DESC_CHARS,
    MAX_GEMINI_DESC_UTF8_BYTES,
    CloudSkillSpec,
)

ALLOWED_TEXT_EXTS: frozenset[str] = frozenset(
    {".md", ".txt", ".json", ".yaml", ".yml", ".csv", ".markdown"}
)


EXCLUDED_ROOT_DIRS: frozenset[str] = frozenset(
    {"scripts", "agents", "__pycache__", ".git", ".pytest_cache"}
)


# Dynamic regex patterns so check_skills.py --check-security never false-triggers.
SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("Google API Key", re.compile("AI" + r"za[0-9A-Za-z_-]{30,}")),
    ("OpenAI/Stripe Secret Key", re.compile(r"\b" + "sk-" + r"[A-Za-z0-9_-]{20,}")),
    ("GitHub Personal Access Token", re.compile(r"\b" + "ghp_" + r"[A-Za-z0-9]{20,}")),
    ("Private Key Block", re.compile("-----BEGIN " + r"(?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
)


def _rewrite_skill_md(raw_text: str, cloud_name: str, cloud_description: str) -> str:
    """Rewrite frontmatter `name` & concise `description` within Gemini 1024-char limit."""
    clean_desc = " ".join(cloud_description.split()).strip()
    if not clean_desc:
        raise ValueError(f"雲端技能說明不可為空：{cloud_name}")
    if len(clean_desc) > MAX_GEMINI_DESC_CHARS:
        raise ValueError(
            f"雲端技能 {cloud_name} 說明超過 {MAX_GEMINI_DESC_CHARS} 字元上限（目前 {len(clean_desc)}）"
        )
    utf8_len = len(clean_desc.encode("utf-8"))
    if utf8_len > MAX_GEMINI_DESC_UTF8_BYTES:
        raise ValueError(
            f"雲端技能 {cloud_name} 說明超過 {MAX_GEMINI_DESC_UTF8_BYTES} UTF-8 bytes 上限（目前 {utf8_len}）"
        )

    normalized = raw_text.replace("\r\n", "\n")
    lines = normalized.splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError(f"SKILL.md 缺少 YAML frontmatter：{cloud_name}")

    end_idx = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end_idx = i
            break
    if end_idx is None:
        raise ValueError(f"SKILL.md 缺少 YAML frontmatter 結尾 '---'：{cloud_name}")

    fm_lines = [
        f"name: {cloud_name}",
        f"description: {json.dumps(clean_desc, ensure_ascii=False)}",
    ]

    body_lines = lines[end_idx + 1 :]
    while body_lines and not body_lines[0].strip():
        body_lines.pop(0)

    out_lines = ["---", *fm_lines, "---", "", CLOUD_ADAPTATION_NOTE.rstrip(), "", *body_lines]
    return "\n".join(out_lines).rstrip() + "\n"


def _scan_for_secrets(text: str, label: str) -> None:
    for rule_name, pat in SECRET_PATTERNS:
        if pat.search(text):
            raise ValueError(f"安全掃描攔截：在 {label} 偵測到疑似 {rule_name}，已中止匯出。")


def _collect_cloud_files(src_skill_dir: Path, spec: CloudSkillSpec) -> dict[str, str]:
    """Collect sanitized text files for one cloud skill bundle."""
    if not CLOUD_NAME_RE.match(spec.cloud_name):
        raise ValueError(f"不合法的雲端技能名稱：{spec.cloud_name}")

    skill_md_path = src_skill_dir / "SKILL.md"
    if not skill_md_path.is_file():
        raise FileNotFoundError(f"找不到來源 SKILL.md：{skill_md_path}")

    files: dict[str, str] = {}
    rewritten_skill = _rewrite_skill_md(
        skill_md_path.read_text(encoding="utf-8"),
        spec.cloud_name,
        spec.cloud_description,
    )
    _scan_for_secrets(rewritten_skill, f"{spec.cloud_name}/SKILL.md")
    files["SKILL.md"] = rewritten_skill

    for fpath in sorted(src_skill_dir.rglob("*")):
        if not fpath.is_file():
            continue
        rel = fpath.relative_to(src_skill_dir)
        parts = rel.parts
        if any(part.startswith(".") for part in parts):
            continue
        if parts[0] in EXCLUDED_ROOT_DIRS:
            continue
        if rel.as_posix() == "SKILL.md":
            continue
        # Only root plain-text metadata (e.g. NOTICE.md) or references/ files are allowed.
        if len(parts) > 1 and parts[0] != "references":
            continue
        if fpath.suffix.lower() not in ALLOWED_TEXT_EXTS:
            continue
        content = fpath.read_text(encoding="utf-8").replace("\r\n", "\n")
        _scan_for_secrets(content, f"{spec.cloud_name}/{rel.as_posix()}")
        files[rel.as_posix()] = content

    return files


def _build_index_readme(selected: tuple[CloudSkillSpec, ...], all_source_names: list[str]) -> str:
    lines = [
        "# Gemini 網頁版／App 雲端可用技能包",
        "",
        "> 本目錄由 `antigravity-agent-setup/scripts/export_gemini_web_skills.py` 自動清洗打包。",
        "> 已移除本機 `scripts/`、隱藏檔與壓縮檔；在 Gemini 網頁版「技能 → 建立 ▾ → 上傳」選擇任一子資料夾即可匯入。",
        "",
        f"## 可上傳技能清單（共 {len(selected)} 顆）",
        "",
        "| 雲端呼叫名（`/` 或 `@`） | 分級 | 來源技能 | 用途 |",
        "| :--- | :---: | :--- | :--- |",
    ]
    for spec in selected:
        lines.append(
            f"| `{spec.cloud_name}` | {spec.tier} | `{spec.source_folder}` | {spec.purpose} |"
        )

    lines.extend(
        [
            "",
            "## 未納入雲端打包之本機技能",
            "",
            "| 來源技能 | 未納入原因 |",
            "| :--- | :--- |",
        ]
    )
    selected_src = {s.source_folder for s in selected}
    for name in sorted(all_source_names):
        if name in selected_src:
            continue
        reason = EXCLUDED_SKILLS_REASON.get(name, "依賴本機終端機、檔案系統或本機 MCP")
        lines.append(f"| `{name}` | {reason} |")

    lines.append("")
    return "\n".join(lines)
