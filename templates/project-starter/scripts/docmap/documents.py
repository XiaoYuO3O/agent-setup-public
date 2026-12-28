"""專案裡有哪些文件，文件裡的連結指到哪裡。"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path, PurePosixPath
from urllib.parse import unquote

from .config import Config

LINK = re.compile(r"\]\((?:<([^>\n]+)>|((?:[^()\s]|\([^()\s]*\))+))(?:\s+\"[^\"\n]*\")?\)")
FENCED = re.compile(r"^[ \t]*(```|~~~).*?^[ \t]*\1", re.S | re.M)
WIKI = re.compile(r"\[\[([^\]|#\n]+)")


def list_docs(root: Path, cfg: Config) -> list[str]:
    """列出 Git 已追蹤或沒被忽略的 .md。

    exclude 的資料夾在查詢時就排除，連檔名都不會列出來。

    Args:
        root: 專案資料夾。
        cfg: 專案設定。

    Returns:
        排序過的相對路徑。
    """
    skip = [f":(exclude,icase){x}" for x in cfg.exclude]
    out = subprocess.run(
        ["git", "-c", "core.quotepath=false", "ls-files", "-z", "-co", "--exclude-standard"]
        + ["--", "*.md", *skip],
        cwd=root,
        capture_output=True,
        encoding="utf-8",
        check=True,
    ).stdout
    return sorted(f for f in set(out.split("\0")) if f and (root / f).is_file())


def resolve(source: str, url: str) -> str | None:
    """文件裡的相對連結變成專案內的路徑。

    Args:
        source: 寫這個連結的文件。
        url: 連結的原文。

    Returns:
        專案內的路徑；網址、頁內連結、指到專案外面的是 None。
    """
    url = unquote(url.split("#")[0])
    if not url or re.match(r"[a-zA-Z][\w+.-]*:", url) or url.startswith("/"):
        return None
    parts: list[str] = []
    for part in (PurePosixPath(source).parent / url).parts:
        if part == "..":
            if not parts:
                return None
            parts.pop()
        elif part != ".":
            parts.append(part)
    return "/".join(parts)


def body(root: Path, source: str) -> str:
    """讀內文，去掉程式碼區塊和行內程式碼。

    Args:
        root: 專案資料夾。
        source: 文件的相對路徑。

    Returns:
        剩下的文字。
    """
    text = (root / source).read_text(encoding="utf-8", errors="replace")
    text = FENCED.sub("", text)
    return re.sub(r"`[^`\n]*`(?!\])", "", text)


def links(root: Path, source: str) -> list[tuple[str, str]]:
    """列出文件裡指到專案內的連結。

    Args:
        root: 專案資料夾。
        source: 文件的相對路徑。

    Returns:
        每個連結的 (原文, 專案內路徑)。
    """
    urls = [a or b for a, b in LINK.findall(body(root, source))]
    return [(url, to) for url in urls if (to := resolve(source, url))]


def wikilinks(root: Path, source: str, files: list[str]) -> list[str]:
    """列出 Obsidian 的 [[筆記]] 連結。

    Args:
        root: 專案資料夾。
        source: 文件的相對路徑。
        files: 專案裡的全部文件。

    Returns:
        找得到的路徑；有好幾個同名的不猜。
    """
    stems: dict[str, list[str]] = {}
    for file in files:
        stems.setdefault(PurePosixPath(file).stem, []).append(file)
    found = []
    for name in (x.strip() for x in WIKI.findall(body(root, source))):
        exact = [f for f in (name, name + ".md") if f in files]
        hit = exact or stems.get(re.sub(r"\.md$", "", name.split("/")[-1]), [])
        if len(hit) == 1:
            found.append(hit[0])
    return found


def goes_to(root: Path, source: str, files: list[str]) -> list[str]:
    """一份文件連到哪些文件。

    Args:
        root: 專案資料夾。
        source: 文件的相對路徑。
        files: 專案裡的全部文件。

    Returns:
        不重複的路徑，依出現順序。
    """
    known = set(files)
    targets = [*(to for _, to in links(root, source)), *wikilinks(root, source, files)]
    return list(dict.fromkeys(to for to in targets if to in known and to != source))
