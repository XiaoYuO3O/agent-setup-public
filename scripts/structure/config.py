"""讀寫 scripts/structure.config.json。"""

from __future__ import annotations

import json
import subprocess
from dataclasses import asdict, dataclass, field
from pathlib import Path

CONFIG = "scripts/structure.config.json"
LIMITS = ("max_file_lines", "max_test_lines", "max_function_lines", "max_inline_lines")


@dataclass
class Config:
    """上限和舊帳。

    exclude 是不看的資料夾，「/data」只算最上層的，「vendor」算每一層的。
    known 是以前就有的問題：{檔案: {哪一種檢查: 當時的數字}}，只能變少不能變多。
    """

    max_file_lines: int = 400
    max_test_lines: int = 600
    max_function_lines: int = 80
    max_inline_lines: int = 30
    exclude: list = field(
        default_factory=lambda: ["/data", "/models", "/build", "/dist", "vendor", "node_modules"]
    )
    known: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        """型別不對就停，不要等到比大小才壞掉。"""
        for name in LIMITS:
            value = getattr(self, name)
            if not isinstance(value, int) or isinstance(value, bool) or value < 1:
                raise ValueError(f"{name} 要是大於 0 的整數，現在是 {value!r}")
        if not isinstance(self.exclude, list) or not isinstance(self.known, dict):
            raise ValueError("exclude 要是清單、known 要是物件")


def _parse(text: str) -> Config:
    return Config(**json.loads(text))


def load(root: Path) -> Config:
    """讀設定；沒有設定檔就用預設的上限。

    Args:
        root: 專案資料夾。

    Returns:
        這個專案的設定。

    Raises:
        ValueError: 不是正確的 JSON，或數字的型別不對。
    """
    path = root / CONFIG
    if not path.is_file():
        return Config()
    return _parse(path.read_text(encoding="utf-8-sig"))  # PowerShell 存檔常帶 BOM


def committed(root: Path) -> Config | None:
    """讀上次提交的設定，用來發現有人直接改大上限或舊帳。

    Args:
        root: 專案資料夾。

    Returns:
        上次提交的設定；還沒提交過就是 None。
    """
    command = ["git", "show", f"HEAD:./{CONFIG}"]
    done = subprocess.run(command, cwd=root, capture_output=True)
    return _parse(done.stdout.decode("utf-8-sig")) if done.returncode == 0 else None


def is_recorded(root: Path) -> bool:
    """是不是已經記過舊帳；記過的時候剛好沒有問題，也算記過。

    Args:
        root: 專案資料夾。
    """
    path = root / CONFIG
    now = path.is_file() and "known" in json.loads(path.read_text(encoding="utf-8-sig"))
    return now or committed(root) is not None


def save(root: Path, cfg: Config) -> None:
    """寫回設定檔。

    Args:
        root: 專案資料夾。
        cfg: 要寫的設定。
    """
    text = json.dumps(asdict(cfg), ensure_ascii=False, indent=2) + "\n"
    path = root / CONFIG
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))
