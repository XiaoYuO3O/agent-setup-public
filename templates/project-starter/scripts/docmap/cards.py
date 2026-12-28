"""算出 Obsidian 卡片的內容。只放標題、主題、路徑、連結，不寫檔。"""

from __future__ import annotations

from pathlib import Path
from urllib.parse import quote

from .config import NOTES, Config, web
from .documents import goes_to
from .topics import ORDERS, TOP, TOPIC_PREFIX, Doc, Topic, parse_map

MARK = "<!-- doc_map.py 產生，手改會被蓋掉 -->"
PICTURE_NAME = "全貌圖.svg"


def _wiki(cfg: Config, name: str) -> str:
    return f"[[{cfg.folder}/{name}|{name}]]"


def _home(cfg: Config, topics: list[Topic]) -> str:
    return "\n".join(
        [
            MARK,
            f"# {TOP}",
            "",
            f"![[{cfg.folder}/{PICTURE_NAME}]]",
            "",
            "## 主題",
            *(f"- {_wiki(cfg, TOPIC_PREFIX + t.name)}" for t in topics),
            "",
            "## 外面",
            f"- [[{NOTES}/{cfg.cockpit}|駕駛艙]]",
            *(f"- [[{NOTES}/{path}|{name}]]" for name, path in cfg.outside.items()),
            "",
        ]
    )


def _topic(cfg: Config, topic: Topic) -> str:
    lines = [MARK, f"# {topic.name}", "", f"回到：{_wiki(cfg, TOP)}", ""]
    for order in ORDERS:
        docs = [d for d in topic.docs if d.order == order]
        if docs:
            lines += [f"## {order}", *(f"- {_wiki(cfg, d.label)}" for d in docs), ""]
    near = [f"- {_wiki(cfg, TOPIC_PREFIX + name)}" for name in topic.near]
    return "\n".join([*lines, "## 連到的主題", *near, ""])


def _doc(cfg: Config, github: str, topic: Topic, doc: Doc, targets: list[str]) -> str:
    local = quote(cfg.local + doc.path, safe="/:")
    return "\n".join(
        [
            MARK,
            f"# {doc.label}",
            "",
            f"主題：{_wiki(cfg, TOPIC_PREFIX + topic.name)}（{doc.order}）",
            f"路徑：`{doc.path}`",
            f"[開原檔（這台電腦）](<file:///{local}>)",
            f"[開原檔（GitHub，手機可用，要登入）](<{github}{quote(doc.path)}>)",
            "",
            "## 連到哪裡",
            *(f"- {_wiki(cfg, name)}" for name in targets),
            "",
        ]
    )


def cards(root: Path, cfg: Config) -> dict[str, str]:
    """算出全部卡片。

    Args:
        root: 專案資料夾。
        cfg: 專案設定。

    Returns:
        {卡片檔名（不含 .md）: 內容}。
    """
    topics, github = parse_map(root, cfg), web(root, cfg)
    label = {d.path: d.label for t in topics for d in t.docs}
    files = [path for path in label if (root / path).is_file()]
    out = {TOP: _home(cfg, topics)}
    for topic in topics:
        out[TOPIC_PREFIX + topic.name] = _topic(cfg, topic)
        for doc in topic.docs:
            # 地圖和歷史檔什麼都連，畫進關聯圖只會變成一團
            busy = doc.path in (cfg.history, cfg.map)
            targets = [] if busy else [label[to] for to in goes_to(root, doc.path, files)]
            out[doc.label] = _doc(cfg, github, topic, doc, targets)
    return out
