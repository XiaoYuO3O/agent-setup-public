"""文件地圖：寫設定、登記原本就有的文件、檢查並更新 Obsidian 卡片。"""

from __future__ import annotations

import json
import re
from pathlib import Path

from wrapup import gitrepo
from wrapup.errors import StopError
from wrapup.process import run_python
from wrapup.textfile import TextFile

from .journal import Journal
from .spec import Spec

SCRIPT = "scripts/doc_map.py"
CONFIG = "docs/map.config.json"
MAP = "docs/MAP.md"
PICTURE = "docs/MAP.svg"
HANDOFF = "handoff.md"
LINK = "- **文件地圖**：[docs/MAP.md](./docs/MAP.md)（找文件先看這裡）"
TODO = "（待寫）"  # doc_map.py 的草稿用這個字表示還沒寫說明
ROW = re.compile(r"^\| \[[^\]]+\]\((?:<([^>]+)>|(\S+))\) \|")
OTHERS = """
## 其他文件
- **什麼時候來**：建專案之前就有的文件，之後可以搬到合適的主題。
- **連到**：專案現況與規則

| 文件 | 看什麼 | 順序 |
| :--- | :--- | :--- |
"""


def config_text(spec: Spec, owner: str, branch: str) -> str:
    """文件地圖的設定內容。

    Args:
        spec: 專案基本資料。
        owner: GitHub 帳號。
        branch: 主要分支。
    """
    data = {
        "name": spec.name,
        "github": f"https://github.com/{owner}/{spec.repo}/blob/{branch}/",
        "local": f"{spec.root.as_posix()}/",
        "cockpit": f"{spec.name}-駕駛艙",
    }
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def trim(text: str, root: Path) -> str:
    """範本地圖列了所有可能的文件；這個專案沒有的就拿掉那一列。

    Args:
        text: 地圖內容。
        root: 專案資料夾，骨架已經放進去。

    Returns:
        只剩存在的文件。
    """

    def exists(line: str) -> bool:
        row = ROW.match(line)
        return not row or (root / "docs" / (row[1] or row[2])).exists()

    # 地圖自己這一列要留著，它等一下才會寫進去
    return "\n".join(x for x in text.split("\n") if "(./MAP.md)" in x or exists(x))


def _known(built: str) -> dict[str, str]:
    """範本地圖裡每份文件寫好的那一列。"""
    rows = ((ROW.match(line), line) for line in built.split("\n"))
    return {row[1] or row[2]: line for row, line in rows if row}


def add_existing(root: Path, built: str) -> int:
    """把還沒登記的文件加進地圖。範本有寫好說明的用範本的，其他先用文件的標題。

    Args:
        root: 專案資料夾。
        built: 填好的範本地圖。

    Returns:
        加了幾份。

    Raises:
        StopError: 文件地圖程式沒跑成。
    """
    code, text = run_python(root, SCRIPT, "--draft", timeout=60)
    if code:
        raise StopError(f"列不出還沒登記的文件：{text.strip()[-300:]}")
    rows = [line for line in text.splitlines() if ROW.match(line)]
    if rows:
        path = root / MAP
        # 有標題的直接當說明；連標題都沒有的留著「待寫」，檢查會要人補
        known = _known(built)
        done = []
        for row in rows:
            match = ROW.match(row)
            plain = re.sub(rf"\| {TODO}(?=[^ |])", "| ", row)
            done.append(known.get(match[1] or match[2], plain))
        old = path.read_text(encoding="utf-8").rstrip()
        # 上次已經加過這個主題、而且在最後面，就接著加列
        last = old.rpartition("\n## ")[2]
        head = "" if last.startswith(OTHERS.split("\n")[1][3:]) else OTHERS
        path.write_bytes(f"{old}\n{head}{chr(10).join(done)}\n".encode())
    return len(rows)


def check(root: Path) -> None:
    """地圖程式會重畫全貌圖；原本就有同名的圖就停，免得蓋掉。

    Args:
        root: 專案資料夾，可以還不存在。

    Raises:
        StopError: 有一張不是地圖程式畫的圖。
    """
    if (root / PICTURE).exists() and not (root / CONFIG).exists():
        raise StopError(f"{PICTURE} 已經有別的圖，地圖程式會重畫它；請先把那張圖改名")


def link_from_handoff(root: Path, journal: Journal) -> str:
    """原本就有的交接單沒有連到地圖時，加一行。地圖從交接單開始走，沒有連就找不到。

    Args:
        root: 專案資料夾。
        journal: 這次放的檔。

    Returns:
        要告訴使用者的事；空的就是沒有。
    """
    path = root / HANDOFF
    if not path.is_file() or MAP in path.read_text(encoding="utf-8", errors="replace"):
        return ""
    mine = gitrepo.is_clean(root, HANDOFF)
    doc = TextFile(path)
    first = next((n for n, x in enumerate(doc.lines) if x.startswith("## ")), len(doc.lines))
    doc.insert(first, [LINK, ""])
    path.write_bytes("\n".join(doc.lines).encode("utf-8"))
    if not mine:
        return f"{HANDOFF} 有你還沒提交的內容，連結加好了，但這個檔沒有幫你提交"
    journal.add(HANDOFF)
    return ""


def unfinished(root: Path) -> list[str]:
    """還有「待寫」要人補的地圖檔；補完再跑一次時要一起提交。

    Args:
        root: 專案資料夾。
    """
    path = root / MAP
    return [MAP] if path.is_file() and TODO in path.read_text(encoding="utf-8") else []


def update(root: Path, vault: Path | None) -> tuple[bool, str]:
    """檢查地圖；有 Obsidian 庫就一起更新卡片。

    Args:
        root: 專案資料夾。
        vault: Obsidian 庫；None 就只檢查。

    Returns:
        (有沒有過, 程式印出的說明)。
    """
    words = ["--cards", "--vault", str(vault)] if vault else ["--check"]
    if not vault and not (root / PICTURE).is_file():
        # 地圖連到全貌圖；沒有庫的電腦也要先畫，不然會被當成壞連結
        run_python(root, SCRIPT, "--cards", "--vault", str(root / "沒有這個庫"), timeout=60)
    code, text = run_python(root, SCRIPT, *words, timeout=120)
    return code == 0, text.strip()
