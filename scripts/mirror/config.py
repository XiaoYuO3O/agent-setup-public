"""哪些檔不公開、哪些一定要有。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Set, Tuple

DEFAULT_PUBLIC_REPO = "https://github.com/XiaoYuO3O/antigravity-agent-setup-public.git"


DEFAULT_BRANCH = "main"


# What stays private (path -> why) and what every public snapshot must contain
CONFIG = json.loads(
    (Path(__file__).resolve().parents[1] / "public_mirror.config.json").read_text(encoding="utf-8")
)


EXCLUDED_REL_PATHS: Set[str] = set(CONFIG["excluded"])


REQUIRED_REL_PATHS: Tuple[str, ...] = tuple(CONFIG["required"])


EXCLUDED_DIR_NAMES = {".git", "__pycache__", ".pytest_cache", ".mypy_cache", "node_modules"}


EXCLUDED_FILE_NAMES = {".DS_Store", "Thumbs.db"}


TEXT_EXTENSIONS = {
    ".md",
    ".py",
    ".json",
    ".yaml",
    ".yml",
    ".txt",
    ".sh",
    ".ps1",
    ".gitignore",
    ".toml",
    ".cfg",
    ".ini",
}


def is_text_file(path: Path) -> bool:
    if path.name in {".gitignore", "LICENSE"}:
        return True
    return path.suffix.lower() in TEXT_EXTENSIONS


def find_missing_required(staged_dir: Path) -> list[str]:
    """列出公開快照裡缺少的必帶檔案。

    Args:
        staged_dir: 已經整理好、準備發布的資料夾。

    Returns:
        缺少的相對路徑，都在就是空的。
    """
    return [rel for rel in REQUIRED_REL_PATHS if not (staged_dir / rel).is_file()]
