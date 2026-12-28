"""檢查地圖：漏登記、重複登記、壞連結、走不到。"""

from __future__ import annotations

import re
from collections import Counter, deque
from pathlib import Path

from .config import Config
from .documents import goes_to, links, list_docs, resolve
from .topics import BAD_NAME, ORDERS, TODO, TOP, TOPIC_PREFIX, Topic, parse_map

MAX_NAME = 80


def steps_from(root: Path, cfg: Config, files: list[str]) -> dict[str, int]:
    """從起點走到每份文件要幾步。

    Args:
        root: 專案資料夾。
        cfg: 專案設定。
        files: 專案裡的全部文件。

    Returns:
        {路徑: 步數}，走不到的不在裡面。
    """
    seen, todo = {cfg.start: 0}, deque([cfg.start])
    while todo:
        at = todo.popleft()
        if at == cfg.history or at not in files:
            continue
        for to in goes_to(root, at, files):
            if to not in seen:
                seen[to] = seen[at] + 1
                todo.append(to)
    return seen


def _registration(cfg: Config, topics: list[Topic], files: list[str]) -> list[str]:
    count = Counter(d.path for t in topics for d in t.docs)
    gone = [p for p in count if p not in files and p not in cfg.local_only]
    return [
        *(f"沒登記：{f}（到 {cfg.map} 找一個主題加一行）" for f in files if not count[f]),
        *(f"登記了 {n} 次：{p}" for p, n in count.items() if n > 1),
        *(f"地圖上有、檔案不在：{p}" for p in gone),
    ]


def _names(topics: list[Topic]) -> list[str]:
    docs = [d for t in topics for d in t.docs]
    cards = [TOP, *(d.label for d in docs), *(TOPIC_PREFIX + t.name for t in topics)]
    count = Counter(x.casefold() for x in cards)
    unusable = [
        x
        for x in [*(d.label for d in docs), *(t.name for t in topics)]
        if BAD_NAME.search(x) or x != x.strip(" .") or len(x) > MAX_NAME
    ]
    return [
        *(f"名稱重複：{x}" for x, n in count.items() if n > 1),
        *(f"名稱不能當檔名：{x}" for x in unusable),
        *(f"順序要寫 {'、'.join(ORDERS)}：{d.label}" for d in docs if d.order not in ORDERS),
        *(f"還沒寫看什麼：{d.label}" for d in docs if TODO in d.about),
    ]


def _topics(topics: list[Topic]) -> list[str]:
    known = {t.name for t in topics}
    alone = [t.name for t in topics if len(topics) > 1 and not t.near]
    return [
        *(f"主題沒有文件：{t.name}" for t in topics if not t.docs),
        *(f"主題沒有連到別的主題：{name}" for name in alone),
        *(
            f"主題「{t.name}」連到不存在的主題：{near}"
            for t in topics
            for near in t.near
            if near not in known
        ),
    ]


def _links(root: Path, cfg: Config, files: list[str]) -> list[str]:
    known = {tuple(x) for x in cfg.known_broken}
    broken = []
    for file in files:
        for url, to in links(root, file):
            # 不該列的資料夾要先跳過，連存不存在都不去查
            if cfg.excluded(to) or (file, url) in known or to in cfg.local_only:
                continue
            if not (root / to).exists():
                broken.append(f"壞連結：{file} → {url}")
    return broken


def check(root: Path, cfg: Config, files: list[str] | None = None) -> list[str]:
    """做全部檢查。

    Args:
        root: 專案資料夾。
        cfg: 專案設定。
        files: 專案裡的全部文件；None 就自己列。

    Returns:
        每一項問題，沒問題就是空的。
    """
    files = list_docs(root, cfg) if files is None else files
    topics = parse_map(root, cfg)
    seen, far = steps_from(root, cfg, files), cfg.max_steps
    lost = [f for f in files if seen.get(f, far + 1) > far]
    return [
        *_registration(cfg, topics, files),
        *_names(topics),
        *_topics(topics),
        *_links(root, cfg, files),
        *(f"從 {cfg.start} {far} 步內走不到：{f}" for f in lost),
    ]


def stale(root: Path, cfg: Config, files: list[str]) -> list[str]:
    """找反引號裡已經不在的 .md 路徑，但同名檔在別處：多半是搬家後沒改到。

    Args:
        root: 專案資料夾。
        cfg: 專案設定。
        files: 專案裡的全部文件。

    Returns:
        每一處的說明。
    """
    where: dict[str, list[str]] = {}
    for file in files:
        where.setdefault(file.split("/")[-1], []).append(file)
    elsewhere = re.compile(r"[~$A-Za-z]:?[\\/]|[~<*]|\.\./\.\.")  # 絕對路徑、萬用字元、別的專案
    found = []
    for file in (f for f in files if f != cfg.history):
        text = (root / file).read_text(encoding="utf-8", errors="replace")
        for path in re.findall(r"`([^`\s|]+/[^`\s|]*?\.md)", text):
            name = path.split("/")[-1]
            if elsewhere.match(path) or {path, resolve(file, path)} & set(files):
                continue
            if not (root / path).exists() and name in where:
                found.append(f"{file} 寫 {path}，現在在 {'、'.join(where[name][:3])}")
    return list(dict.fromkeys(found))
