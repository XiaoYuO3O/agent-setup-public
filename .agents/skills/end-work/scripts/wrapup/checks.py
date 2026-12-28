"""跑專案原有的檢查。一次最多兩個，用低優先權，不搶別的工作。"""

from __future__ import annotations

import shlex
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from .process import run
from .settings import Project

WORKERS = 2


@dataclass
class Result:
    """一項檢查的結果。"""

    command: str
    code: int
    seconds: float
    output: str


def _run_one(project: Project, command: str) -> Result:
    words, begin = shlex.split(command), time.time()
    interpreters = {"python": sys.executable, "venv": str(Path(project.python).expanduser())}
    words[0] = interpreters.get(words[0], words[0])
    done = run(words, project.path, project.timeout, project.env, gently=True)
    return Result(command, done.code, time.time() - begin, done.text)


def run_all(project: Project) -> list[Result]:
    """跑專案登記的全部檢查。

    Args:
        project: 專案設定。

    Returns:
        每項檢查的結果，順序和登記的一樣。
    """
    with ThreadPoolExecutor(WORKERS) as pool:
        return list(pool.map(lambda command: _run_one(project, command), project.checks))
