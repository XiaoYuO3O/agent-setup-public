"""專案裡有哪些程式檔。"""

from __future__ import annotations

import ast
import re
import subprocess
from pathlib import Path, PurePosixPath

from .config import Config

PYTHON = {".py"}
SCRIPT = {".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx"}
WEB = {".html", ".htm"}
OTHER = {".css", ".java", ".kt", ".go", ".rs", ".cs", ".ps1", ".sh"}
CODE = PYTHON | SCRIPT | WEB | OTHER
TEST_FOLDERS = {"tests", "test", "__tests__", "gametest"}
TEST_NAME = re.compile(r"[._](test|spec)\.\w+$")  # login.test.js、login_test.go


def suffix(path: str) -> str:
    """副檔名，一律小寫。

    Args:
        path: 檔案路徑。
    """
    return PurePosixPath(path).suffix.lower()


def is_test(path: str) -> bool:
    """是不是測試檔。測試一條一條列，可以比一般程式長一點。

    Args:
        path: 專案內的路徑。
    """
    *folders, name = PurePosixPath(path).parts
    by_name = name.startswith("test_") or name == "conftest.py" or bool(TEST_NAME.search(name))
    return by_name or bool(TEST_FOLDERS & set(folders))


def read(root: Path, path: str) -> str:
    """讀程式檔的內容。

    Args:
        root: 專案資料夾。
        path: 專案內的路徑。
    """
    return (root / path).read_text(encoding="utf-8-sig", errors="replace")


def parse(root: Path, path: str) -> ast.Module:
    """把 Python 檔解析成語法樹；語法錯誤的訊息裡會有檔名。

    Args:
        root: 專案資料夾。
        path: 專案內的路徑。
    """
    return ast.parse(read(root, path), filename=path)


def _skip(name: str) -> str:
    # 「/data」只排除最上層的；程式套件裡的 app/models/ 是程式，不能跟著漏掉
    inside = name[1:] if name.startswith("/") else f"**/{name}"
    return f":(exclude,glob,icase){inside}/**"


def list_code(root: Path, cfg: Config) -> list[str]:
    """列出 Git 已追蹤或沒被忽略的程式檔。

    Args:
        root: 專案資料夾。
        cfg: 上限和要排除的資料夾。

    Returns:
        排序過的相對路徑，不含壓縮過的（*.min.js）和排除的資料夾。
    """
    out = subprocess.run(
        ["git", "-c", "core.quotepath=false", "ls-files", "-z", "-co", "--exclude-standard"]
        + ["--", ".", *map(_skip, cfg.exclude)],
        cwd=root,
        capture_output=True,
        encoding="utf-8",
        check=True,
    ).stdout
    found = {p for p in out.split("\0") if suffix(p) in CODE and ".min." not in p}
    return sorted(p for p in found if (root / p).is_file())
