"""登記到收工程式的專案清單，之後開工、收工才認得這個專案。"""

from __future__ import annotations

import json
import os

from wrapup import settings
from wrapup.errors import StopError

from .spec import Spec

CHECKS = [
    "python scripts/workspace_doctor.py --offline --block-only",
    "python scripts/check_structure.py",
]


def add(spec: Spec) -> str:
    """加進清單，已經有的不動。

    Args:
        spec: 專案基本資料。

    Returns:
        做了什麼，給人看的。

    Raises:
        StopError: 清單壞了；不覆蓋，免得弄丟其他專案的設定。
    """
    path = settings.HOME / "projects.json"
    try:
        book = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    except ValueError as error:
        raise StopError(f"專案清單讀不懂，沒有登記：{path}（{error}）") from error
    if spec.repo in book:
        return f"「{spec.repo}」原本就登記了"
    book[spec.repo] = {"path": spec.root.as_posix(), "checks": CHECKS}
    path.parent.mkdir(parents=True, exist_ok=True)
    spare = path.with_suffix(".tmp")  # 先寫旁邊再換過去，寫到一半斷電也不會弄壞清單
    spare.write_bytes((json.dumps(book, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    os.replace(spare, path)
    return f"登記好了，開工和收工都用「{spec.repo}」這個名字"
