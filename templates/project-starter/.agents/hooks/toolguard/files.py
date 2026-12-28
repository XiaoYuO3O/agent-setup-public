"""讀寫檔案的檢查：機密檔、唯讀資料夾、門禁設定。"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from .decision import Decision, _ask, _deny, _force_ask
from .event import _extract_target_path

READ_TOOLS = frozenset({"read_file", "view_file"})


WRITE_TOOLS = frozenset(
    {
        "edit_file",
        "write_file",
        "replace_file_content",
        "multi_replace_file_content",
        "write_to_file",
    }
)


STRUCTURE_CONFIG = "structure.config.json"
READONLY_DIR_NAMES = frozenset({"clipping", "創作庫"})


SERVICE_ACCOUNT_RE = re.compile(r"service[-_]?account.*\.json$", re.IGNORECASE)


def _is_sensitive_filename(file_path: Path) -> Optional[str]:
    name_lower = file_path.name.lower()
    env_prefix = ".env"
    if name_lower == env_prefix or (
        name_lower.startswith(env_prefix + ".") and name_lower != env_prefix + ".example"
    ):
        return f"禁止存取敏感環境變數檔：{file_path.name}"
    if file_path.suffix.lower() in {".pem", ".key"}:
        return f"禁止存取私鑰憑證檔：{file_path.name}"
    if "firebase-adminsdk" in name_lower and name_lower.endswith(".json"):
        return f"禁止存取 Firebase Admin SDK 私鑰：{file_path.name}"
    if SERVICE_ACCOUNT_RE.search(name_lower):
        return f"禁止存取 Service Account 憑證檔：{file_path.name}"
    return None


def _resolve_under_root(raw_path: str, project_root: Path) -> Tuple[Path, bool]:
    p = Path(raw_path).expanduser()  # ~/ 開頭是家目錄，不是專案裡叫「~」的資料夾
    if not p.is_absolute():
        p = project_root / p
    resolved = p.resolve()
    root_resolved = project_root.resolve()
    try:
        resolved.relative_to(root_resolved)
        return resolved, True
    except ValueError:
        return resolved, False


def _is_readonly_asset_path(raw_path: str, resolved_path: Path, project_root: Path) -> bool:
    root_resolved = project_root.resolve()
    parts_to_check = list(Path(raw_path).parts)
    try:
        rel = resolved_path.relative_to(root_resolved)
        parts_to_check.extend(rel.parts)
    except ValueError:
        parts_to_check.extend(resolved_path.parts)
    for part in parts_to_check:
        if part.lower() in READONLY_DIR_NAMES or part in READONLY_DIR_NAMES:
            return True
    return False


def _evaluate_file_tool(tool_name: str, args: Dict[str, Any], project_root: Path) -> Decision:
    raw_path = _extract_target_path(args)
    if not raw_path:
        return _ask("未提供明確檔案路徑，交由權限策略確認。")

    resolved_path, in_workspace = _resolve_under_root(raw_path, project_root)
    sensitive_reason = _is_sensitive_filename(resolved_path)
    if sensitive_reason:
        return _deny(sensitive_reason)

    if tool_name in WRITE_TOOLS and _is_readonly_asset_path(raw_path, resolved_path, project_root):
        return _deny("禁止修改唯讀資產目錄（Clipping/、創作庫/）。")

    if tool_name in WRITE_TOOLS and resolved_path.name == STRUCTURE_CONFIG:
        return _force_ask("這個檔記錄程式分工的舊帳和上限，改它等於放寬門禁，須人工確認。")

    if not in_workspace:
        return _ask("目標檔案位於工作區外，請確認是否允許存取。")

    return {"decision": "allow"}
