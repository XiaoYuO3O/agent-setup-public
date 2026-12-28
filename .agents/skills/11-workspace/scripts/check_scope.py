#!/usr/bin/env python3
"""check_scope.py — 跨 Agent 任務單的寫入範圍檢核（協定見 docs/agent-tasks/README.md）。

模式（可同時給任務單與 --all-claimed）：
  TASK.md [--base COMMIT]   讀任務單 YAML 前言的 write_scope，比對 git status（含未追蹤檔）；
                            給 --base 時另比對 COMMIT...HEAD 之間提交改到的檔（git diff --name-only）
  TASK.md --staged          只比對已暫存（git add）的檔；同一工作樹有別的 Agent 在改時，commit 前用這個
  TASK.md --base COMMIT --accept [--head REV]
                            派單者驗收：只比對 COMMIT..REV（預設 HEAD）之間「提交訊息含 task_id」的提交改到的檔，
                            不看工作樹（同一工作樹裡別人的提交與未提交修改不算進來）；找不到這類提交回 2
  --all-claimed            docs/agent-tasks/ 內所有 status: claimed 的任務單，write_scope 兩兩不得交集
  --list                    開工用：逐行列出 open／claimed 任務單（[任務單] 開頭），並做 --all-claimed 檢查
  --static                  驗證 docs/agent-tasks/ 每張任務單的格式＋claimed 交集（不看 git 狀態；pytest 用）
  --fixture-dir DIR         以 DIR/task.md、DIR/changed_paths.txt、DIR/tasks/ 取代真實任務單與 git 輸出（突變測試用）

比對規則：路徑一律轉成 POSIX 形式、Unicode NFC、不分大小寫；write_scope 項目結尾為 / 是資料夾（含底下所有層），
否則是單一檔案（不做前綴比對，handoff.md 不涵蓋 handoff.md.bak）。不支援萬用字元、絕對路徑與 ..。
共用索引 handoff.md（README 規則 4：一單一行）兩張 claimed 單都列入時只記 [說明]，不判交集。

結束碼：全過 0；任一路徑越界或 write_scope 交集 1；找不到任務單、YAML 解析失敗、缺 task_id／status／write_scope、
git 指令失敗等「沒查成」一律 2（判定不合格優先）。

YAML：有 PyYAML 就用 yaml.safe_load；沒有時改用內建精簡解析器（只支援「鍵: 值」、「- 清單項目」與一層巢狀
「鍵: 值」），遇到不支援的寫法一律回 2，不猜。全域技能版（11-workspace/scripts/check_scope.py）與專案版同一份。
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from taskscope.cli import main  # noqa: E402 - 要先加路徑才找得到

if __name__ == "__main__":
    raise SystemExit(main())
