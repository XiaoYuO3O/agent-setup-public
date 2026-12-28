"""複製一份乾淨的檔，換掉個人資料。"""

from __future__ import annotations

import re
import shutil
from pathlib import Path
from typing import List, Set, Tuple

from .config import EXCLUDED_DIR_NAMES, EXCLUDED_FILE_NAMES, EXCLUDED_REL_PATHS, is_text_file


def copy_clean_tree(src_root: Path, dst_root: Path) -> Tuple[int, List[str]]:
    """Copy repo files into dst_root while excluding private files and caches."""
    copied = 0
    excluded: List[str] = []
    ignore_names = shutil.ignore_patterns(
        "__pycache__",
        "*.pyc",
        ".DS_Store",
        "Thumbs.db",
        ".env",
        ".env.*",
        "projects.json",  # private project list belongs in ~/.wrapup, never in a repo
    )

    def ignore(dir_path: str, names: List[str]) -> Set[str]:
        ignored = set(ignore_names(dir_path, names))
        rel_dir = Path(dir_path).relative_to(src_root)
        for name in names:
            nested = (rel_dir / name).as_posix()
            if nested in EXCLUDED_REL_PATHS:
                ignored.add(name)
                excluded.append(nested)
        return ignored

    for item in sorted(src_root.iterdir()):
        rel = item.name
        if rel in EXCLUDED_REL_PATHS or rel in EXCLUDED_DIR_NAMES or rel in EXCLUDED_FILE_NAMES:
            excluded.append(rel)
            continue

        target = dst_root / rel
        if item.is_dir():
            shutil.copytree(item, target, ignore=ignore)
            for sub in target.rglob("*"):
                if sub.is_file():
                    copied += 1
        elif item.is_file():
            if item.name.startswith(".env"):
                excluded.append(rel)
                continue
            shutil.copy2(item, target)
            copied += 1

    return copied, excluded


def sanitize_text(rel_posix: str, content: str, public_repo_url: str) -> str:
    """Apply deterministic de-personalization rules to a text file."""
    updated = content

    # 1. Replace specific GoogleDrive-<email> folders with generic placeholder
    updated = re.sub(
        r"GoogleDrive-(?!\*|<email>|x\b)[A-Za-z0-9._%+-@]+",
        "GoogleDrive-<email>",
        updated,
    )

    # 2. Replace macOS personal /Users/<name>/ paths
    replacement_user = "/Users/demo/" if rel_posix.startswith("tests/") else "/Users/<user>/"
    updated = re.sub(
        r"/Users/(?!<user>|demo\b|USER\b)[A-Za-z0-9._-]+/",
        replacement_user,
        updated,
    )

    # 3. Replace private dotfiles repo reference with generic placeholder
    updated = re.sub(r"<your-github>/dotfiles", "<your-github>/dotfiles", updated)

    # 4. In README.md, point clone URL to the public mirror repo
    if rel_posix == "README.md":
        updated = updated.replace(
            "https://github.com/XiaoYuO3O/antigravity-agent-setup.git",
            public_repo_url,
        )

    # 5. In ANTIGRAVITY.md, replace personal cockpit note name with generic placeholder
    if rel_posix == "ANTIGRAVITY.md":
        updated = updated.replace(
            "/Users/<user>/Library/CloudStorage/GoogleDrive-<email>/My Drive/Ai agent/AGENTS.md",
            "~/Library/CloudStorage/GoogleDrive-<email>/My Drive/Ai agent/AGENTS.md",
        )
        updated = updated.replace(
            "/Users/<user>/Library/CloudStorage/GoogleDrive-<email>/My Drive/Ai agent/Obsidian Vault/01-專案與主題 (Projects)/Ai-agent初始設定-駕駛艙.md",
            "~/Library/CloudStorage/GoogleDrive-<email>/My Drive/Ai agent/Obsidian Vault/01-專案與主題 (Projects)/<專案名稱>-駕駛艙.md",
        )
        updated = updated.replace(
            r"g:\我的雲端硬碟\Ai agent\Obsidian Vault\01-專案與主題 (Projects)\Ai-agent初始設定-駕駛艙.md",
            r"g:\我的雲端硬碟\Ai agent\Obsidian Vault\01-專案與主題 (Projects)\<專案名稱>-駕駛艙.md",
        )

    return updated


def sanitize_tree(dst_root: Path, public_repo_url: str) -> List[str]:
    """Sanitize all text files in dst_root and return relative paths modified."""
    modified: List[str] = []
    for path in sorted(dst_root.rglob("*")):
        if not path.is_file() or not is_text_file(path):
            continue
        rel_posix = path.relative_to(dst_root).as_posix()
        try:
            original = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        sanitized = sanitize_text(rel_posix, original, public_repo_url)
        if sanitized != original:
            path.write_text(sanitized, encoding="utf-8")
            modified.append(rel_posix)
    return modified
