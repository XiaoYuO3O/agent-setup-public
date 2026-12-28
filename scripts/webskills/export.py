"""匯出；內容沒變就不重寫。"""

from __future__ import annotations

import hashlib
import shutil
from pathlib import Path

from .catalog import SELECTED_CLOUD_SKILLS
from .convert import _build_index_readme, _collect_cloud_files


def _content_hash(text: str) -> str:
    return hashlib.sha256(text.replace("\r\n", "\n").encode("utf-8")).hexdigest()


class _Writer:
    """寫檔、刪檔並計數；沒有 apply 時只計數。"""

    def __init__(self, apply: bool, skills: int) -> None:
        self.apply = apply
        self.stats = {"skills": skills, "added": 0, "updated": 0, "removed": 0, "unchanged": 0}

    def write(self, path: Path, content: str) -> None:
        """內容一樣就不重寫，免得雲端硬碟又同步一次。"""
        if not path.is_file():
            kind = "added"
        elif _content_hash(path.read_text(encoding="utf-8")) != _content_hash(content):
            kind = "updated"
        else:
            kind = "unchanged"
        self.stats[kind] += 1
        if self.apply and kind != "unchanged":
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")

    def remove(self, path: Path) -> None:
        """刪掉不再需要的檔或資料夾。"""
        self.stats["removed"] += 1
        if self.apply and path.is_dir():
            shutil.rmtree(path)
        elif self.apply:
            path.unlink()


def _prune(output_dir: Path, wanted: dict[str, dict[str, str]], writer: _Writer) -> None:
    for existing in list(output_dir.iterdir()) if output_dir.is_dir() else []:
        keep = wanted if existing.is_dir() else ("README.md",)
        if existing.name not in keep:
            writer.remove(existing)


def _sync_skill(folder: Path, files: dict[str, str], writer: _Writer) -> None:
    if folder.is_dir():
        for existing in [p for p in folder.rglob("*") if not p.is_dir()]:
            if existing.relative_to(folder).as_posix() not in files:
                writer.remove(existing)
        if writer.apply:  # 檔案刪光後留下的空資料夾
            for sub in sorted((p for p in folder.rglob("*") if p.is_dir()), reverse=True):
                if not any(sub.iterdir()):
                    sub.rmdir()
    for rel, content in sorted(files.items()):
        writer.write(folder / rel, content)


def export_cloud_skills(
    source_skills_dir: Path,
    output_dir: Path,
    *,
    apply: bool = False,
) -> dict[str, int]:
    """Export all cloud-compatible skills to output_dir and prune stale entries."""
    if not source_skills_dir.is_dir():
        raise FileNotFoundError(f"來源技能目錄不存在：{source_skills_dir}")
    all_names = [
        p.name
        for p in sorted(source_skills_dir.iterdir())
        if p.is_dir() and not p.name.startswith(".") and p.name != "__pycache__"
    ]
    wanted = {
        spec.cloud_name: _collect_cloud_files(source_skills_dir / spec.source_folder, spec)
        for spec in SELECTED_CLOUD_SKILLS
    }
    writer = _Writer(apply, len(wanted))
    if apply:
        output_dir.mkdir(parents=True, exist_ok=True)
    _prune(output_dir, wanted, writer)
    writer.write(output_dir / "README.md", _build_index_readme(SELECTED_CLOUD_SKILLS, all_names))
    for name, files in sorted(wanted.items()):
        _sync_skill(output_dir / name, files, writer)
    return writer.stats
