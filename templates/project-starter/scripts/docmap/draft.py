"""把還沒登記的文件印成可以貼進地圖的表格列。"""

from __future__ import annotations

import re
from pathlib import Path, PurePosixPath

from .config import Config
from .documents import body, list_docs
from .topics import BAD_NAME, TODO, parse_map

COMMON = ("readme", "skill", "index", "handoff", "claude", "agents")  # 到處都有的檔名


def relative(cfg: Config, path: str) -> str:
    """算出地圖裡要寫的連結；中文照寫，只處理會弄壞連結的字。

    Args:
        cfg: 專案設定。
        path: 文件的相對路徑。

    Returns:
        可以直接放進 Markdown 連結的文字。
    """
    folder = PurePosixPath(cfg.map).parent
    base, up = folder.as_posix(), len(folder.parts)
    if up and path.startswith(base + "/"):
        url = "./" + path[len(base) + 1 :]
    else:
        url = ("../" * up or "./") + path
    url = url.replace("%", "%25").replace("#", "%23")
    return f"<{url}>" if re.search(r"[\s()]", url) else url


def _label(path: str, used: set[str]) -> str:
    file = PurePosixPath(path)
    name = file.stem
    if name.lower() in COMMON and "/" in path:
        name = f"{file.parent.name}-{name}"
    name = BAD_NAME.sub(" ", name).strip(" .")[:60]
    label, number = name, 2
    while label.casefold() in used:
        label, number = f"{name}-{number}", number + 1
    used.add(label.casefold())
    return label


def draft(root: Path, cfg: Config) -> str:
    """列出還沒登記的文件，依資料夾分組。

    Args:
        root: 專案資料夾。
        cfg: 專案設定。

    Returns:
        表格列；名稱取檔名，「看什麼」要自己補。
    """
    topics = parse_map(root, cfg) if (root / cfg.map).is_file() else []
    docs = [d for t in topics for d in t.docs]
    have, used = {d.path for d in docs}, {d.label.casefold() for d in docs}
    groups: dict[str, list[str]] = {}
    for file in (f for f in list_docs(root, cfg) if f not in have):
        heads = (x for x in body(root, file).split("\n") if re.match(r"#{1,3} ", x))
        about = re.sub(r"[|\n]", " ", next(heads, "").lstrip("# ").strip())[:60]
        row = f"| [{_label(file, used)}]({relative(cfg, file)}) | {TODO}{about} | 再看 |"
        groups.setdefault(PurePosixPath(file).parent.as_posix(), []).append(row)
    lines = [x for g, rows in groups.items() for x in (f"\n### {g}（{len(rows)}）", *rows)]
    return "\n".join(lines) or "全部都登記了"
