"""HTML 裡塞了大段 CSS 或 JavaScript。"""

from __future__ import annotations

import re
from pathlib import Path

from .config import Config
from .files import WEB, read, suffix
from .finding import Finding

# 一次從頭掃到尾，註解掉的 <script> 才不會被算進去
BLOCK = re.compile(
    r"<!--.*?-->|<style\b[^>]*>(?P<css>.*?)</style>"
    r"|<script\b(?P<tag>[^>]*)>(?P<js>.*?)</script>",
    re.S | re.I,
)
NOT_CODE = re.compile(r"\bsrc\s*=|type\s*=\s*[\"']?(application/(ld\+)?json|importmap)", re.I)
LINE_WIDTH = 100


def _lines(blocks: list[str]) -> int:
    # 壓成一行也照長度算，不能用這招躲過
    return sum(
        max(len(block.strip().splitlines()), len(block.strip()) // LINE_WIDTH) for block in blocks
    )


def inline_code(root: Path, cfg: Config, files: list[str]) -> list[Finding]:
    """找內嵌太多 CSS 或 JavaScript 的網頁。

    Args:
        root: 專案資料夾。
        cfg: 上限。
        files: 全部程式檔。

    Returns:
        每個網頁一項。
    """
    found = []
    for path in (p for p in files if suffix(p) in WEB):
        blocks = list(BLOCK.finditer(read(root, path)))
        css = _lines([x["css"] for x in blocks if x["css"]])
        js = _lines([x["js"] for x in blocks if x["js"] and not NOT_CODE.search(x["tag"])])
        if css + js > cfg.max_inline_lines:
            advice = f"內嵌 CSS {css} 行、JavaScript {js} 行：分成 .css 和 .js 檔，HTML 只負責內容"
            found.append(Finding(path, "inline_lines", css + js, advice))
    return found
