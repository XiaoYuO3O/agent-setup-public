"""讀 docs/MAP.md 的主題和表格。"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from .config import Config
from .documents import resolve

TOP = "00 文件地圖"
TOPIC_PREFIX = "主題-"
ORDERS = ("先看", "再看", "舊")
TODO = "（待寫）"
BAD_NAME = re.compile(r'[\\/:*?"<>|#^\[\]]')  # 不能當檔名或 Obsidian 連結的字
ROW = re.compile(r"^\| \[([^\]]+)\]\((?:<([^>]+)>|(\S+))\) \| (.+) \| (\S+) \|$")


@dataclass
class Doc:
    """地圖上的一份文件。"""

    path: str
    label: str
    about: str
    order: str


@dataclass
class Topic:
    """一個主題，near 是連到的其他主題。"""

    name: str
    near: list = field(default_factory=list)
    docs: list = field(default_factory=list)


def parse_map(root: Path, cfg: Config) -> list[Topic]:
    """讀出全部主題。

    Args:
        root: 專案資料夾。
        cfg: 專案設定。

    Returns:
        依地圖上的順序。
    """
    topics: list[Topic] = []
    inside = False
    for line in (root / cfg.map).read_text(encoding="utf-8").split("\n"):
        if line.startswith("# "):
            inside = False
        elif line.startswith("## "):
            inside = True
            topics.append(Topic(line[3:].strip()))
        elif inside and line.startswith("- **連到**："):
            names = line.split("：", 1)[1].split("、")
            topics[-1].near = [x.strip() for x in names if x.strip()]
        elif inside and (match := ROW.match(line)):
            url = match[2] or match[3]
            path = resolve(cfg.map, url) or url
            topics[-1].docs.append(Doc(path, match[1], match[4], match[5]))
    return topics
