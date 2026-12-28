"""各處的技能是不是同一份。"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

from .report_rules import IGNORE_DIR_NAMES, IGNORE_FILE_NAMES


def _hash_skill_tree(base_dir: Path) -> dict[str, str]:
    """Build relative-path -> sha256 map for all skill files, normalized for CRLF/LF."""
    hashes: dict[str, str] = {}
    if not base_dir.is_dir():
        return hashes
    for skill_dir in sorted(base_dir.iterdir()):
        if not skill_dir.is_dir() or skill_dir.name in IGNORE_DIR_NAMES:
            continue
        for fpath in sorted(skill_dir.rglob("*")):
            if not fpath.is_file():
                continue
            if any(part in IGNORE_DIR_NAMES for part in fpath.relative_to(base_dir).parts):
                continue
            if fpath.name in IGNORE_FILE_NAMES:
                continue
            raw = fpath.read_bytes()
            # Normalize CRLF -> LF on text-like files to stay consistent across Win/Mac
            if fpath.suffix.lower() in {
                ".md",
                ".py",
                ".json",
                ".yaml",
                ".yml",
                ".ps1",
                ".sh",
                ".txt",
            }:
                raw = raw.replace(b"\r\n", b"\n")
            rel = fpath.relative_to(base_dir).as_posix()
            hashes[rel] = hashlib.sha256(raw).hexdigest()
    return hashes


def default_sync_targets() -> list[Path]:
    home = Path.home()
    targets = [
        home / ".agents" / "skills",
        home / ".gemini" / "config" / "skills",
        home / ".claude" / "skills",
        home / ".config" / "opencode" / "skills",
    ]
    gd: Path | None = None
    if sys.platform == "win32":
        for cand in (
            Path(r"g:\我的雲端硬碟\Ai agent\.agents\skills"),
            Path(r"g:\My Drive\Ai agent\.agents\skills"),
        ):
            if cand.parent.exists():
                gd = cand
                break
    else:
        cloud_root = home / "Library" / "CloudStorage"
        if cloud_root.is_dir():
            for gd_dir in sorted(cloud_root.glob("GoogleDrive-*")):
                for drive_name in ("My Drive", "我的雲端硬碟"):
                    cand = gd_dir / drive_name / "Ai agent" / ".agents" / "skills"
                    if cand.parent.exists():
                        gd = cand
                        break
                if gd is not None:
                    break
    if gd is not None:
        targets.append(gd)
    else:
        print(
            "[提醒] 未偵測到 Google Drive 掛載目錄（Ai agent/.agents），本次僅比對 4 處本機全域技能目錄。",
            file=sys.stderr,
        )
    return targets


def check_sync_parity(source_skills_dir: Path, targets: list[Path]) -> list[str]:
    """H3: Verify SHA-256 parity between source skills dir and all target directories."""
    defects: list[str] = []
    src_map = _hash_skill_tree(source_skills_dir)
    if not src_map:
        return [f"H3: 來源技能目錄為空：{source_skills_dir}"]

    for target in targets:
        if not target.is_dir():
            defects.append(f"H3: 同步目標目錄不存在：{target}")
            continue
        dst_map = _hash_skill_tree(target)
        missing = sorted(set(src_map) - set(dst_map))
        extra = sorted(set(dst_map) - set(src_map))
        changed = sorted(k for k in (set(src_map) & set(dst_map)) if src_map[k] != dst_map[k])

        if missing:
            defects.append(
                f"H3: {target} 缺少 {len(missing)} 個檔案（例：{', '.join(missing[:3])}）"
            )
        if extra:
            defects.append(
                f"H3: {target} 多出 {len(extra)} 個未納管檔案（例：{', '.join(extra[:3])}）"
            )
        if changed:
            defects.append(
                f"H3: {target} 有 {len(changed)} 個檔案內容與來源不一致（例：{', '.join(changed[:3])}）"
            )

    return defects
