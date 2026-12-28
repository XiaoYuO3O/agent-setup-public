"""跨 Agent 任務單：呼叫 check_scope.py 列出來。不認領、不改單。"""

from __future__ import annotations

from pathlib import Path

from wrapup.process import crashed, run_python

FOLDER = "docs/agent-tasks"
SHARED = Path(__file__).resolve().parents[3] / "11-workspace/scripts/check_scope.py"
TAIL = 6  # 沒查成時，至少把最後幾行印出來，原因多半在那裡
VERDICTS = {0: "", 1: "有兩張進行中的任務單範圍重疊，比較晚認領的那張不能開工，請使用者決定"}


def listing(root: Path) -> list[str]:
    """列出任務單和範圍檢查結果。

    Args:
        root: 專案資料夾。

    Returns:
        要印的行；專案沒有任務單資料夾就是空的。
    """
    if not (root / FOLDER).is_dir():
        return []
    own = root / "scripts/check_scope.py"
    script = own if own.is_file() else SHARED
    if not script.is_file():
        return ["沒查成：找不到 check_scope.py，不能當成沒有任務單"]
    code, text = run_python(root, script, "--list", timeout=60)
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if code not in VERDICTS or crashed(text):
        last = len(lines) - TAIL
        shown = [x for number, x in enumerate(lines) if x.startswith("[") or number >= last]
        left = [f"（另有 {len(lines) - len(shown)} 行沒列）"] if len(shown) < len(lines) else []
        return [f"沒查成（結束碼 {code}），不能當成沒有任務單", *shown, *left]
    return [*filter(None, [VERDICTS[code]]), *(x for x in lines if x.startswith("["))]
