"""規則檔和門禁檔有哪些。只看在不在、有多長，不讀內容。"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

RULES = ("antigravity.md", "claude.md", "agents.md")
FALLBACK = ("readme.md", "spec.md", "plan.md", "gemini.md")
GATES = ("rubric.md", "specs/需求.md", "specs/規格.md", ".claude/settings.json", ".claude/hooks")
MAX_LINES = 200


@dataclass
class Blueprint:
    """專案有哪些規則檔和門禁檔。"""

    rules: list[tuple[str, int]] = field(default_factory=list)
    is_fallback: bool = False
    present: list[str] = field(default_factory=list)
    absent: list[str] = field(default_factory=list)


def _line_count(path: Path) -> int:
    return len(path.read_text(encoding="utf-8", errors="ignore").splitlines())


def _pick(root: Path, wanted: tuple[str, ...]) -> list[tuple[str, int]]:
    # 檔名不分大小寫，Mac 和 Linux 才找得到同一個檔
    files = {p.name.lower(): p for p in root.iterdir() if p.is_file()}
    return [(files[name].name, _line_count(files[name])) for name in wanted if name in files]


def read(root: Path) -> Blueprint:
    """盤點規則檔和門禁檔。

    Args:
        root: 專案資料夾。

    Returns:
        規則檔和行數，以及有哪些、缺哪些門禁檔。
    """
    result = Blueprint(_pick(root, RULES))
    if not result.rules:
        result.rules, result.is_fallback = _pick(root, FALLBACK), True
    for parent in root.parents:
        if (parent / "AGENTS.md").is_file():
            path = parent / "AGENTS.md"
            result.rules.append((path.as_posix(), _line_count(path)))
    for gate in GATES:
        (result.present if (root / gate).exists() else result.absent).append(gate)
    checks = sorted(p.name for p in root.glob("scripts/check_*.py"))
    if checks:
        result.present.append(f"scripts/check_*.py {len(checks)} 支")
    return result
