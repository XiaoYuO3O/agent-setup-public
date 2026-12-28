"""把範本複製進專案，已經有的一律不覆蓋。"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .launcher import adapt_hook_json, default_python_cmd
from .plan import KB_DIRS, package_files, plan_target_files, source_name


def _copy(template_dir: Path, target_dir: Path, rel: str, python_cmd: str) -> None:
    text = (template_dir / source_name(rel)).read_text(encoding="utf-8")
    target = target_dir / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    # 一律寫成 LF：write_text 在 Windows 會換成 CRLF，跨電腦時整個檔都變成差異
    target.write_bytes(adapt_hook_json(rel, text, python_cmd).encode("utf-8"))


def install_project_files(
    target_dir: Path,
    template_dir: Path,
    scale: str = "lightweight",
    harness_only: bool = False,
    with_kb: bool = False,
    with_loop: bool = False,
    with_mcp: bool = False,
    python_cmd: str | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """補齊專案缺少的檔。

    Args:
        target_dir: 專案資料夾。
        template_dir: 範本資料夾。
        scale: 規模，lightweight 或 full。
        harness_only: 只裝門禁。
        with_kb: 知識庫專案。
        with_loop: 要自動修復迴圈。
        with_mcp: 要 MCP 設定範例。
        python_cmd: Hook 裡啟動 Python 的指令；None 就依作業系統決定。
        dry_run: 只看會做什麼。

    Returns:
        新增了哪些、跳過哪些。

    Raises:
        FileNotFoundError: 範本少了檔；這時一個檔都還沒複製。
    """
    command = python_cmd or default_python_cmd()
    planned = plan_target_files(scale, harness_only, with_kb, with_loop, with_mcp)
    planned += package_files(template_dir)
    if missing := [x for x in planned if not (template_dir / source_name(x)).is_file()]:
        raise FileNotFoundError(f"找不到範本檔案：{'、'.join(missing)}（{template_dir}）")
    new = [rel for rel in planned if not (target_dir / rel).exists()]
    folders = KB_DIRS if with_kb else ()
    new_dirs = [name for name in folders if not (target_dir / name).exists()]
    if not dry_run:
        target_dir.mkdir(parents=True, exist_ok=True)
        for rel in new:
            _copy(template_dir, target_dir, rel, command)
        for name in new_dirs:
            (target_dir / name).mkdir()
    return {
        "target_dir": str(target_dir),
        "template_dir": str(template_dir),
        "scale": scale,
        "harness_only": harness_only,
        "python_cmd": command,
        "dry_run": dry_run,
        "created": [] if dry_run else new,
        "would_create": new if dry_run else [],
        "skipped": [rel for rel in planned if rel not in new],
        "created_dirs": [] if dry_run else new_dirs,
        "would_create_dirs": new_dirs if dry_run else [],
        "skipped_dirs": [name for name in folders if name not in new_dirs],
    }
