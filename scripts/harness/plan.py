"""決定要裝哪些檔。要增減新專案的內容，改這裡的清單。"""

from __future__ import annotations

from pathlib import Path

CORE_DOC_FILES = (
    "ANTIGRAVITY.md",
    "CLAUDE.md",
    "AGENTS.md",
    "handoff.md",
    "rubric.md",
    "specs/需求.md",
    "docs/MAP.md",
    ".gitignore",
)
MANDATORY_HARNESS_FILES = (
    "scripts/workspace_doctor.py",
    "scripts/check_structure.py",
    "scripts/doc_map.py",
    ".claude/settings.json",
    ".claude/hooks/stop_check.py",
    ".agents/hooks.json",
    ".agents/hooks/pre_tool_guard.py",
    ".agents/hooks/stop_check.py",
)
TOOL_PACKAGES = ("scripts/structure", "scripts/docmap", ".agents/hooks/toolguard")  # 整個資料夾的 .py 都要
FULL_EXTRA_FILES = ("specs/規格.md", ".claude/agents/rubric-reviewer.md")
KB_EXTRA_FILES = (".claude/rules/readonly-assets.md",)
KB_DIRS = ("Clipping", "創作庫", "知識庫")
LOOP_EXTRA_FILES = ("scripts/run_loop.py",)
MCP_EXTRA_FILES = (".mcp.example.json",)
SCALES = ("lightweight", "full")
RENAMED = {".gitignore": "gitignore.txt"}  # 範本裡叫 .gitignore 的話，會對範本資料夾自己生效


def source_name(rel: str) -> str:
    """範本裡的檔名；多半和裝進專案後的一樣。

    Args:
        rel: 裝進專案後的相對路徑。
    """
    return RENAMED.get(rel, rel)


def package_files(template_dir: Path) -> list[str]:
    """列出整包要裝的程式，範本多一個檔就會自動跟著裝。

    Args:
        template_dir: 範本資料夾。

    Returns:
        排序過的相對路徑。

    Raises:
        FileNotFoundError: 範本裡沒有這一包。
    """
    found: list[str] = []
    for package in TOOL_PACKAGES:
        names = sorted(path.name for path in (template_dir / package).glob("*.py"))
        if not names:
            raise FileNotFoundError(f"找不到範本檔案：{template_dir / package}")
        found += [f"{package}/{name}" for name in names]
    return found


def plan_target_files(
    scale: str = "lightweight",
    harness_only: bool = False,
    with_kb: bool = False,
    with_loop: bool = False,
    with_mcp: bool = False,
) -> list[str]:
    """依規模和選項列出要裝的檔，不含整包的程式。

    Args:
        scale: 規模，lightweight 或 full。
        harness_only: 只裝門禁，不裝說明文件。
        with_kb: 知識庫專案。
        with_loop: 要自動修復迴圈。
        with_mcp: 要專案自己的 MCP 設定範例。

    Returns:
        不重複的相對路徑。

    Raises:
        ValueError: 不認得的規模。
    """
    if scale not in SCALES:
        raise ValueError(f"Unsupported scale: {scale}")
    groups = (
        (not harness_only, CORE_DOC_FILES),
        (True, MANDATORY_HARNESS_FILES),
        (scale == "full", FULL_EXTRA_FILES),
        (with_kb, KB_EXTRA_FILES),
        (with_loop, LOOP_EXTRA_FILES),
        (with_mcp, MCP_EXTRA_FILES),
    )
    return list(dict.fromkeys(name for wanted, names in groups if wanted for name in names))
