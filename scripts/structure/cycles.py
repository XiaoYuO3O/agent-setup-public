"""檔案互相引用繞成一圈：改一個就會動到全部，也沒辦法單獨測試。

只看 Python 和 JavaScript／TypeScript；函式裡面才匯入的不算，因為載入時不會繞圈。
"""

from __future__ import annotations

import ast
import re
import sys
from collections.abc import Iterator
from pathlib import Path, PurePosixPath

from .config import Config
from .files import PYTHON, SCRIPT, parse, read, suffix
from .finding import Finding

JS_IMPORT = re.compile(
    r"^\s*(?:import|export)\s+(?!type\b)(?:[^'\";]*?\sfrom\s+)?['\"](\.[^'\"]+)['\"]"
    r"|^(?:const|let|var)\s[^=\n]+=\s*require\(\s*['\"](\.[^'\"]+)['\"]",
    re.M,
)
ONLY_TYPES = re.compile(r"(?:import|export)\s*\{(?:\s*type\s[^,}]*,?)+\s*\}")  # 編譯後就不見了
Graph = dict  # {檔案: {它引用的檔案}}


def _top_level(nodes: list[ast.stmt]) -> Iterator[ast.stmt]:
    for node in nodes:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            yield node
        elif isinstance(node, ast.If) and "TYPE_CHECKING" not in ast.dump(node.test):
            yield from _top_level([*node.body, *node.orelse])
        elif isinstance(node, ast.Try):
            handlers = [x for handler in node.handlers for x in handler.body]
            yield from _top_level([*node.body, *handlers, *node.orelse])


def _module(base: PurePosixPath, dotted: str, known: set[str]) -> str | None:
    target = base.joinpath(*[x for x in dotted.split(".") if x])
    names = (f"{target}.py", f"{target}/__init__.py")
    return next((name for name in names if name in known), None)


def _python(root: Path, path: str, known: set[str]) -> set[str]:
    here, found = PurePosixPath(path).parent, set()
    for node in _top_level(parse(root, path).body):
        if isinstance(node, ast.Import):
            wanted = [(None, alias.name) for alias in node.names]
        else:
            inside = [f"{node.module or ''}.{alias.name}" for alias in node.names]
            wanted = [(node.level, name) for name in inside]
        for level, name in wanted:
            if not level and name.split(".")[0] in sys.stdlib_module_names:
                continue  # 套件裡剛好有 logging.py 時，import logging 還是標準庫那個
            folders = [here, *here.parents, PurePosixPath("src")]
            # 套件裡面的檔，不能不寫套件名就直接匯入
            bases = [x for x in folders if str(x / "__init__.py") not in known]
            if level:
                bases = [[here, *here.parents][min(level - 1, len(here.parents))]]
            parent = name.rpartition(".")[0]
            hits = (
                _module(base, x, known) for base in bases for x in (name, parent) if x.strip(".")
            )
            if hit := next((x for x in hits if x), None):
                found.add(hit)
    return found - {path}


def _javascript(root: Path, path: str, known: set[str]) -> set[str]:
    found = set()
    for match in JS_IMPORT.finditer(read(root, path)):
        if ONLY_TYPES.match(match[0].strip()):
            continue
        parts: list[str] = []
        for part in (PurePosixPath(path).parent / (match[1] or match[2])).parts:
            parts = parts[:-1] if part == ".." else [*parts, part]
        target = "/".join(parts)
        stems = (target, re.sub(r"\.\w+$", "", target), f"{target}/index")
        names = [stem + end for stem in stems for end in ("", *sorted(SCRIPT))]
        if hit := next((name for name in names if name in known), None):
            found.add(hit)
    return found - {path}


def _reach(graph: Graph, start: str) -> set[str]:
    seen, todo = set(), [start]
    while todo:
        for to in graph.get(todo.pop(), ()):
            if to not in seen:
                seen.add(to)
                todo.append(to)
    return seen


def import_cycles(root: Path, cfg: Config, files: list[str]) -> list[Finding]:
    """找互相引用繞成一圈的檔案。

    Args:
        root: 專案資料夾。
        cfg: 沒有用到，為了和其他檢查長得一樣。
        files: 全部程式檔。

    Returns:
        每一圈一項，記在排序最前面的那個檔。
    """
    del cfg
    known = set(files)
    graph: Graph = {p: _python(root, p, known) for p in files if suffix(p) in PYTHON}
    scripts = {p for p in files if suffix(p) in SCRIPT}  # 也會匯入 .css，但它不會再引用別人
    graph.update({p: _javascript(root, p, scripts) for p in scripts})
    reach = {path: _reach(graph, path) for path in graph}
    found, done = [], set()
    for path in sorted(graph):
        ring = sorted(to for to in reach[path] if path in reach[to])
        if len(ring) > 1 and path not in done:
            done.update(ring)
            text = f"{len(ring)} 個檔互相引用繞成一圈：{'、'.join(ring[:6])}"
            found.append(Finding(path, "cycle", len(ring), text))
    return found
