"""檔案太長、函式太長。"""

from __future__ import annotations

import ast
from pathlib import Path

from .config import Config
from .files import PYTHON, WEB, is_test, parse, read, suffix
from .finding import Finding


def long_files(root: Path, cfg: Config, files: list[str]) -> list[Finding]:
    """找超過行數上限的檔。

    Args:
        root: 專案資料夾。
        cfg: 上限。
        files: 全部程式檔。

    Returns:
        每個太長的檔一項。HTML 是內容，不看總長，只看有沒有塞 CSS 和 JavaScript。
    """
    found = []
    for path in (p for p in files if suffix(p) not in WEB):
        limit = cfg.max_test_lines if is_test(path) else cfg.max_file_lines
        count = len(read(root, path).splitlines())
        if count > limit:
            text = f"{count} 行，超過 {limit} 行：把不同的事拆到不同檔案"
            found.append(Finding(path, "file_lines", count, text))
    return found


def long_functions(root: Path, cfg: Config, files: list[str]) -> list[Finding]:
    """找超過行數上限的 Python 函式。

    Args:
        root: 專案資料夾。
        cfg: 上限。
        files: 全部程式檔。

    Returns:
        每個檔一項，數字是全部超過的行數加起來；只記最長的，再多加一個長函式就看不出來。
    """
    found = []
    for path in (p for p in files if suffix(p) in PYTHON):
        sizes = [
            (node.end_lineno - node.lineno + 1, node.name)
            for node in ast.walk(parse(root, path))
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        ]
        if long := sorted((x for x in sizes if x[0] > cfg.max_function_lines), reverse=True):
            names = "、".join(f"{name}() {count} 行" for count, name in long[:5])
            text = f"{names}，超過 {cfg.max_function_lines} 行：一個函式只做一件事"
            over = sum(count - cfg.max_function_lines for count, _ in long)
            found.append(Finding(path, "function_over", over, text))
    return found
