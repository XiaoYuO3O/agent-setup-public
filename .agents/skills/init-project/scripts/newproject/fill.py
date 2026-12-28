"""把範本裡的空格填好。只改文字，不碰檔案。"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass

from wrapup.errors import StopError
from wrapup.settings import NOTES

from . import traits
from .spec import Spec

WINDOWS_ROOT = "C:\\Users\\USER\\Projects\\<repo_name>"
MAC_VAULT = "~/Library/CloudStorage/GoogleDrive-*/My Drive/Ai agent/Obsidian Vault"
GOAL = re.compile(r"`?<用 2～3 行[^>]*>`?")
EXAMPLE = re.compile(r"（例：`[^`]*<email>[^`]*`）")
STAMP = re.compile(r"YYYY-MM-DD HH:MM（[^）]*）")
# 這幾個一定要填到；rubric 和需求裡的其他 <…> 是留給使用者寫的
GOAL_HERE = "\x00目標\x00"  # 先占位
LEFT = re.compile(
    r"<(專案名稱|repo_name|email|OBSIDIAN_VAULT_MAC|日期|電腦|全貌圖|地圖首頁|用 2～3 行)"
)


@dataclass(frozen=True)
class Facts:
    """填空要用的事實。

    has_vault 是這台電腦有沒有雲端的 Obsidian 庫；沒有的話，交接單要寫等補建。
    """

    owner: str
    today: str
    has_vault: bool = True

    @property
    def machine(self) -> str:
        """現在用的是哪種電腦。"""
        return {"win32": "Win", "darwin": "Mac"}.get(sys.platform, sys.platform)


def fill(name: str, text: str, spec: Spec, facts: Facts) -> str:
    """填好一個檔。

    Args:
        name: 檔案的相對路徑。
        text: 範本內容。
        spec: 專案基本資料。
        facts: 帳號、日期、有沒有 Obsidian。

    Returns:
        填好的內容。

    Raises:
        StopError: 有空格沒填到，多半是範本改過而這裡沒有跟著改。
    """
    text = traits.apply(name, text, spec.traits, spec.scale)
    if sys.platform == "win32":
        text = text.replace(WINDOWS_ROOT, str(spec.root))
        text = text.replace("C:/Users/USER/Projects/<repo_name>", spec.root.as_posix())
    text = GOAL.sub(GOAL_HERE, text)
    text = STAMP.sub(f"{facts.today}（{facts.machine}｜初始化專案）", EXAMPLE.sub("", text))
    if name == "handoff.md" and not facts.has_vault:
        text = _note_missing_vault(text)
    for blank, value in {
        "<OBSIDIAN_VAULT_MAC>": MAC_VAULT,
        "GoogleDrive-<email>": "GoogleDrive-*",
        "github.com/XiaoYuO3O/": f"github.com/{facts.owner}/",
        "<全貌圖>": "全貌圖：[MAP.svg](./MAP.svg)。",
        "<地圖首頁>": f"{NOTES}/{spec.name}-地圖/00 文件地圖",
        "<專案名稱>": spec.name,
        "<repo_name>": spec.repo,
        "<日期>": facts.today,
        "<電腦>": facts.machine,
    }.items():
        text = text.replace(blank, value)
    if left := LEFT.search(text):
        raise StopError(f"範本的 {name} 還有空格沒填到：{left[0]}…，請更新 newproject/fill.py")
    # 使用者寫的目標最後才放，裡面的 <…> 才不會被當成空格
    return text.replace(GOAL_HERE, spec.goal.strip())


def _note_missing_vault(text: str) -> str:
    head = re.search(r"^## 🧪.*\n", text, re.M)
    if not head:
        raise StopError("範本的 handoff.md 沒有 🧪 未驗證 段落，請更新 newproject/fill.py")
    note = (
        "- 建立專案時這台電腦沒有 Google 雲端的 Obsidian 庫：回到有雲端的電腦，"
        "再跑一次 init-project 補駕駛艙，並執行 `python scripts/doc_map.py --cards`。\n"
    )
    rest = text[head.end() :]
    first, _, others = rest.partition("\n")
    return text[: head.end()] + note + (others if first.startswith("- 無") else rest)
