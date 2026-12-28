"""讀懂 AI 寫的摘要。"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from .errors import StopError

OPEN_MARKS = {
    "失敗": "❌",
    "受阻": "⏸",
    "未驗證": "🧪",
    "下一步": "🎯",
}  # 段落名稱 → 交接單標題的符號
TITLE = re.compile(r"(feat|fix|docs|refactor|test|chore)\([^()\s]+\): \S.*")
MAX_TITLE = 80


@dataclass
class Summary:
    """一次收工的摘要。"""

    title: str = ""
    signature: str = ""
    done: list[str] = field(default_factory=list)
    resolved: list[str] = field(default_factory=list)
    open_items: dict[str, list[str]] = field(default_factory=lambda: {k: [] for k in OPEN_MARKS})
    raw: str = ""

    @property
    def headline(self) -> str:
        """給人看的標題，去掉前面的 `類型(範圍): `。"""
        return self.title.split(": ", 1)[-1]

    def bucket(self, heading: str) -> list[str]:
        """找出段落對應的清單。

        Args:
            heading: 摘要裡 `##` 後面的字。

        Returns:
            可以直接加入條目的清單。

        Raises:
            StopError: 不認得這個段落。
        """
        if heading == "完成":
            return self.done
        if heading == "解決":
            return self.resolved
        if heading in self.open_items:
            return self.open_items[heading]
        raise StopError(f"摘要裡不認得的段落「{heading}」")


def _validate(result: Summary) -> None:
    if not TITLE.fullmatch(result.title) or len(result.title) > MAX_TITLE:
        raise StopError(
            f"「標題：」要寫成 類型(範圍): 摘要，{MAX_TITLE} 字以內；"
            "類型只能用 feat、fix、docs、refactor、test、chore"
        )
    if not re.search(r"\S+ <\S+@\S+>$", result.signature):
        raise StopError("要有「署名：模型名字 <email>」，如實寫出是哪個 AI 做的")
    if not (result.done or result.resolved or any(result.open_items.values())):
        raise StopError("摘要是空的")


def parse(text: str) -> Summary:
    """把摘要文字變成 Summary。

    Args:
        text: 摘要全文，格式見 cli.py 的說明。

    Returns:
        檢查過格式的摘要。

    Raises:
        StopError: 格式不對，或內容是空的。
    """
    result, items = Summary(raw=text), None
    for line in text.splitlines():
        if match := re.match(r"標題[：:]\s*(.+)", line):
            result.title = match[1].strip()
        elif match := re.match(r"署名[：:]\s*(.+)", line):
            result.signature = match[1].strip()
        elif match := re.match(r"##\s*(.+?)\s*$", line):
            items = result.bucket(match[1])
        elif line.strip() and items is not None:
            if line.startswith("- "):
                items.append(line.rstrip())
            elif items and line.startswith("  "):
                items[-1] += "\n" + line.rstrip()
            else:
                raise StopError(f"摘要每一條要用「- 」開頭：{line[:40]}")
    _validate(result)
    return result


def load(path: Path) -> Summary:
    """讀摘要檔。

    Args:
        path: 摘要檔的位置，UTF-8。

    Returns:
        檢查過格式的摘要。
    """
    return parse(path.read_text(encoding="utf-8-sig"))
