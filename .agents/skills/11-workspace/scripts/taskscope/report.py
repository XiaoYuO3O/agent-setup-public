"""累積問題，最後一起印。"""

from __future__ import annotations


class EnvError(Exception):
    """沒查成（缺檔、解析失敗、git 失敗）：回 2，不能當成通過。"""


class Report:
    def __init__(self) -> None:
        self.failures: list[str] = []
        self.env_errors: list[str] = []
        self.notes: list[str] = []

    def fail(self, msg: str) -> None:
        self.failures.append(msg)

    def env(self, msg: str) -> None:
        self.env_errors.append(msg)

    def note(self, msg: str) -> None:
        self.notes.append(msg)

    def code(self) -> int:
        return 1 if self.failures else (2 if self.env_errors else 0)

    def print(self, title: str) -> None:
        for m in self.notes:
            print(f"[說明] {m}")
        for m in self.failures:
            print(f"[不合格] {m}")
        for m in self.env_errors:
            print(f"[環境錯誤] {m}")
        state = {0: "通過", 1: "不合格", 2: "環境錯誤"}[self.code()]
        print(f"{title}：{state}（不合格 {len(self.failures)}、環境錯誤 {len(self.env_errors)}）")
