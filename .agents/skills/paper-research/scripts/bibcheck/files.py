"""找出並讀入交件的 JSON。"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List

DEFAULT_REL_DIR = Path("research") / "antigravity_raw"


DEFAULT_REL_OUT = Path("research") / "verify" / "bib_report.json"


FILE_RE = re.compile(r"^D(\d+)\.json$")


# ---------------- 讀檔、查詢、報告 ----------------
ID_RE = re.compile(r"^D\d+-\d+$")


class EnvError(Exception):
    """沒查成（結束碼 2）。"""


def discover_files(raw_dir: Path) -> List[Path]:
    if not raw_dir.is_dir():
        return []
    files = [p for p in raw_dir.iterdir() if FILE_RE.match(p.name)]
    return sorted(files, key=lambda p: int(FILE_RE.match(p.name).group(1)))  # type: ignore[union-attr]


def load_sources(files: List[Path]) -> List[Dict[str, Any]]:
    sources: List[Dict[str, Any]] = []
    for f in files:
        try:
            data = json.loads(f.read_text(encoding="utf-8-sig"))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise EnvError(
                f"{f.name} 無法解析：{type(exc).__name__} 第 {getattr(exc, 'lineno', '?')} 行"
            )
        srcs = data.get("sources") if isinstance(data, dict) else None
        if not isinstance(srcs, list):
            raise EnvError(f"{f.name} 沒有 sources 清單（格式不對，先跑 check_raw.py）")
        for i, s in enumerate(srcs, 1):
            if not (
                isinstance(s, dict)
                and isinstance(s.get("id_local"), str)
                and ID_RE.match(s["id_local"])
            ):
                raise EnvError(f"{f.name} 第 {i} 筆 id_local 格式不對（先跑 check_raw.py）")
            sources.append(s)
    return sources
