"""吞掉錯誤假裝成功：接住所有錯誤卻什麼都不做，也沒寫原因。"""

from __future__ import annotations

import ast
import re
from pathlib import Path

from .config import Config
from .files import PYTHON, SCRIPT, parse, read, suffix
from .finding import Finding

BROAD = {"Exception", "BaseException"}
EMPTY_CATCH = re.compile(
    r"\bcatch\s*(?:\([^)]*\))?\s*\{\s*\}"  # catch (e) {}
    r"|\.catch\(\s*(?:async\s+)?(?:\([^)]*\)|\w+)\s*=>\s*\{\s*\}"  # .catch(() => {})
    r"|\.catch\(\s*(?:async\s+)?function\b[^(]*\([^)]*\)\s*\{\s*\}"
)
TEXT = re.compile(
    r"\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`|//[^\n]*|/\*.*?\*/", re.S
)


def _is_silent(handler: ast.ExceptHandler, lines: list[str]) -> bool:
    names = (
        {x.id for x in ast.walk(handler.type) if isinstance(x, ast.Name)} if handler.type else BROAD
    )
    nothing = all(
        isinstance(x, (ast.Pass, ast.Continue))
        or (isinstance(x, ast.Expr) and isinstance(x.value, ast.Constant))
        for x in handler.body
    )
    # 有寫註解說明為什麼可以略過的，不算
    explained = any("#" in line for line in lines[handler.lineno - 1 : handler.end_lineno])
    return bool(names & BROAD) and nothing and not explained


def _without_text(code: str) -> str:
    # 字串和註解裡的 catch {} 不是程式；換成一個記號，「有寫註解說明」才看得出來。行數不變
    return TEXT.sub(lambda match: "¤" + "\n" * match[0].count("\n"), code)


def swallowed(root: Path, cfg: Config, files: list[str]) -> list[Finding]:
    """找接住所有錯誤卻什麼都不做的地方。

    Args:
        root: 專案資料夾。
        cfg: 沒有用到，為了和其他檢查長得一樣。
        files: 全部程式檔。

    Returns:
        每個檔一項，數字是有幾處。
    """
    del cfg
    found = []
    for path in files:
        if suffix(path) in PYTHON:
            lines = read(root, path).splitlines()
            tree = parse(root, path)
            handlers = [x for x in ast.walk(tree) if isinstance(x, ast.ExceptHandler)]
            spots = [x.lineno for x in handlers if _is_silent(x, lines)]
        elif suffix(path) in SCRIPT:
            code = _without_text(read(root, path))
            spots = [code.count("\n", 0, x.start()) + 1 for x in EMPTY_CATCH.finditer(code)]
        else:
            continue
        if spots:
            where = "、".join(str(x) for x in spots[:5])
            advice = f"第 {where} 行接住錯誤卻什麼都不做：說明原因，或寫註解說為什麼可以略過"
            found.append(Finding(path, "swallowed", len(spots), advice))
    return found
