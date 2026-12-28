"""專案屬性會影響哪幾行。要新增一種屬性，改這裡。"""

from __future__ import annotations

import re

from wrapup.errors import StopError

DRIVE = "**Google Drive 專案資料夾"  # 沒有大檔的專案不需要這一欄
DRIVE_RULE = "非私密大檔改存上述 Google Drive 對應專案資料夾"
ASK_RULE = "非私密大檔要放 Google Drive 時，先問使用者並把位置寫進這個檔"
NO_SPEC = {  # 輕量專案沒有 specs/規格.md，不能叫人去讀
    "AGENTS.md": (" 與 `specs/規格.md`", ""),
    "handoff.md": (
        "或完成 `specs/規格.md`（Mermaid 流程圖＋狀態機＋紅隊挑錯）",
        "，需要完整規格時用 `init-project` 加 `--full` 補上",
    ),
    "rubric.md": ("`specs/需求.md`、`specs/規格.md` 之流程圖／狀態機", "`specs/需求.md`"),
}
EXTRA = {  # 屬性 → {檔案: (加在哪個段落最後, 內容)}
    "edu": {
        "ANTIGRAVITY.md": (
            "## 3. 常駐紅線與禁止事項",
            "- **學生資料去識別化（本專案必守）**：學生端只收「班級＋座號」（如 `71533`），"
            "畫面、資料庫欄位、匯出檔都不得出現真實姓名。",
        ),
        "rubric.md": (
            "## 一、硬檢核",
            "- [ ] **H5（學生資料去識別化）**：表單欄位、資料庫 Schema 和安全規則只接受"
            "班級＋座號；用真實姓名送出的測試必須被拒絕。",
        ),
    },
}


def _drop_item(text: str, start: str) -> str:
    # 拿掉一條和它縮排的子項
    return re.sub(rf"^- {re.escape(start)}.*\n(?:[ \t]+.*\n)*", "", text, flags=re.M)


def _swap(name: str, text: str, old: str, new: str) -> str:
    if old not in text:
        raise StopError(f"範本的 {name} 找不到「{old}」，請更新 newproject/traits.py")
    return text.replace(old, new)


def _append(text: str, heading: str, line: str) -> str:
    begin = text.find(heading)
    if begin < 0:
        raise StopError(f"範本沒有「{heading}」段落，請更新 newproject/traits.py")
    end = re.search(r"^(?:---|## )", text[begin + len(heading) :], re.M)
    stop = begin + len(heading) + end.start() if end else len(text)
    return f"{text[:stop].rstrip()}\n{line}\n\n{text[stop:]}"


def apply(name: str, text: str, traits: frozenset[str], scale: str) -> str:
    """依屬性加上或拿掉內容。

    Args:
        name: 檔案的相對路徑。
        text: 範本內容。
        traits: 這個專案的屬性。
        scale: lightweight 或 full；輕量的沒有 specs/規格.md。

    Returns:
        改好的內容。

    Raises:
        StopError: 範本改過，找不到要加的段落。
    """
    if "files" not in traits:
        text = _drop_item(text, DRIVE).replace(DRIVE_RULE, ASK_RULE)
    if scale == "lightweight" and name in NO_SPEC:
        text = _swap(name, text, *NO_SPEC[name])
    for trait in sorted(traits & set(EXTRA)):
        if name in EXTRA[trait]:
            text = _append(text, *EXTRA[trait][name])
    return text
