"""把檔案放進專案，並記下哪些是這支程式放的。

記錄放在 .git 裡面：中途停下再跑一次時，才知道哪些檔該由這裡提交，不會混到別人的。
"""

from __future__ import annotations

import json
from pathlib import Path

from wrapup import gitrepo

NAME = "new-project.json"


class Journal:
    """這個專案由這支程式放進去、還沒提交的檔。"""

    def __init__(self, root: Path):
        """讀取上次留下的記錄。

        Args:
            root: 專案資料夾，已經有 .git。
        """
        self._root = root
        self._path = Path(gitrepo.git(root, "rev-parse", "--absolute-git-dir").strip()) / NAME
        found = self._path.is_file()
        self.names: list[str] = json.loads(self._path.read_text("utf-8")) if found else []

    def add(self, name: str) -> None:
        """記下一個檔，馬上寫進磁碟。

        Args:
            name: 相對路徑。
        """
        if name not in self.names:
            self.names.append(name)
            self._path.write_text(json.dumps(self.names, ensure_ascii=False), encoding="utf-8")

    def put(self, name: str, data: bytes) -> bool:
        """專案裡沒有這個檔才放進去。

        Args:
            name: 相對路徑。
            data: 檔案內容。

        Returns:
            有沒有放；已經有的一律不動。
        """
        path = self._root / name
        if path.exists():
            return False
        path.parent.mkdir(parents=True, exist_ok=True)
        self.add(name)
        path.write_bytes(data)
        return True

    def close(self, keep: list[str]) -> None:
        """都提交了，記錄可以丟掉。

        Args:
            keep: 還要請人補內容的檔；留著，下次再跑時才會一起提交。
        """
        self._path.unlink(missing_ok=True)
        self.names = []
        for name in keep:
            self.add(name)
