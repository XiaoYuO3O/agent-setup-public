# 跨 Agent 任務單協定（`docs/agent-tasks/`）

> 目的：讓 Claude Code、AntiGravity、Codex、OpenCode **同時**在同一個專案工作而不互相覆寫。
> `handoff.md` 只當索引（一行一單）；每件指派工作各有一張任務單，認領、範圍、驗收、回報都寫在單內。
> 專案啟用方式：把本檔複製成專案的 `docs/agent-tasks/README.md`。`start-work`／`end-work` 看到 `docs/agent-tasks/` 就會照本協定開工、收工與驗收。
> 檢核工具 `<check_scope>`：專案有 `scripts/check_scope.py` 用專案版，否則用全域技能 `11-workspace/scripts/check_scope.py`（不需 PyYAML；macOS 用 `python3`）。

## 流程一覽
| 階段 | 誰 | 做什麼 | 檢核 |
| :-- | :-- | :-- | :-- |
| 派單 | 派單者 | 照下方範本寫任務單（`status: open`），`handoff.md`「📬 指派中任務」加一行，記下派單當下的 commit | `python <check_scope> --static` |
| 認領 | 受派者（開工時） | 先問使用者；只改 `status: claimed`、`claimed_at` 與 `handoff.md` 本單那一行 | `python <check_scope> --list` |
| 執行 | 受派者 | 只寫 `write_scope`；提交訊息必含 `task_id` | — |
| 收工自檢 | 受派者 | 回報四欄、`status: done`／`blocked` | `python <check_scope> <任務單>`（或 `--staged`、`--base main`） |
| 驗收結案 | 派單者 | 範圍、acceptance、抽驗來源；通過後更新駕駛艙 | `python <check_scope> <任務單> --base <派單 commit> --accept` |

## 檔名
`<受派 Agent 代號>-<YYYY-MM-DD>-<兩位序號>-<主題>.md`，例：`AG-2026-12-19-01-M2查證.md`（AG＝AntiGravity、CC＝Claude Code、CX＝Codex、OC＝OpenCode）。

## 任務單開頭必填欄位
| 欄位 | 內容 |
| :-- | :-- |
| `task_id`、`assignee`、`requested_by`、`created` | 任務代號、受派 Agent、派單者、日期 |
| `status` | `open` → `claimed`（附 `claimed_at`）→ `done`／`blocked`；只有受派者改 |
| `write_scope` | **只能寫**的路徑清單（資料夾結尾加 `/`；不支援萬用字元、絕對路徑與 `..`）；清單外一律唯讀 |
| `read_only` | 必讀的輸入檔 |
| `deliverables` | 產出檔路徑 |
| `acceptance` | 可直接執行、以 Exit Code `0` 判定的檢核指令 |
| `stop` | `MAX_ITERS`、`TIME_BUDGET`、`NO_PROGRESS` 三道上限（`PASS` 即 acceptance） |

## 規則
1. **只寫 `write_scope`**：收工前用 `<check_scope>` 自檢，Exit `0` 才能提交。受派者不得自己擴大 `write_scope`；確實需要時寫進回報「⏸️ 受阻」，請派單者改單。
2. **同一工作樹並行時的 Git 紀律**：commit 只 `git add <write_scope 內的路徑>`；**禁止** `git add -A`、`git add .`、`git stash`、`git checkout -- .`、`git reset --hard`（會連帶動到另一個 Agent 尚未提交的檔）。誤改範圍外的檔只還原那一個檔。`git push` 照專案規則先經使用者確認。
3. **提交訊息必含 `task_id`**：派單者用 `--accept` 只驗收這些提交，同一工作樹裡別人的提交與未提交修改不會被算進來。派單者自己的後續修正提交若也寫了 `task_id`，驗收時加 `--head <受派者最後一個提交>`。
4. **寫入範圍不可重疊**：兩張 `claimed` 任務單的 `write_scope` 有交集時，`claimed_at` 較晚的那張不得開工；要並行改程式碼時改用 `git worktree`（各自分支），合併前由另一個 Agent 審查 diff。`handoff.md` 是共用索引例外（一單一行，`check_scope` 只提示不判交集，同一工作樹內勿同時改）。
5. **回報寫在任務單底部**，分欄：✅ 完成（附檢核指令與 Exit Code）、❌ 失敗／待修、⏸️ 受阻／等外部條件、🧪 未驗證。`handoff.md` 只把該行狀態改掉。
6. **驗收由派單者做**：`--accept` Exit `0`、acceptance 指令全 `0`；查證類工作至少抽 3 條來源重開原文比對。小錯由派單者直接修正並在任務單底部「派單者驗收」記錄；大錯寫明退回原因，請使用者轉告受派者。
7. **Obsidian 駕駛艙由派單者更新**（2026-12-19 使用者確認）：受派者不寫駕駛艙，派單者驗收通過後收工時更新一次，避免多方同時改同一份雲端檔。
8. **Stop hook 不做越界檢查**（需要知道哪張是自己的單，放收工步驟）；任務單格式與 claimed 交集可放進測試（`--static`）。

## `check_scope` 結束碼
`0` 通過；`1` 越界或 `write_scope` 交集（`[不合格]` 行寫出路徑或兩張單）；`2` 沒查成（找不到單、YAML 壞掉、缺 `task_id`／`status`／`write_scope`、git 失敗、`--accept` 找不到含 `task_id` 的提交）。**`2` 不得當成通過或「沒有任務單」**。

## 任務單範本
```markdown
---
task_id: AG-YYYY-MM-DD-01
title: 一句話任務名
assignee: AntiGravity
requested_by: Claude Code
created: YYYY-MM-DD
status: open
claimed_at:
write_scope:
  - research/主題/
  - docs/agent-tasks/AG-YYYY-MM-DD-01-主題.md   # 只改 status、claimed_at 與底部回報
  - handoff.md                                 # 只改「📬 指派中任務」本單那一行
read_only:
  - specs/規格.md
deliverables:
  - research/主題/report.md
acceptance:
  - python -X utf8 scripts/check_xxx.py research/主題/report.md
stop:
  MAX_ITERS: 每項最多 3 輪
  TIME_BUDGET: 2 小時
  NO_PROGRESS: 連續 2 輪沒有新進展就停，記為未驗證
---

# AG-YYYY-MM-DD-01：一句話任務名

## 背景
## 要做的事
## 產出格式
## 不做的事

## 回報（受派 Agent 填寫）
- ✅ 完成：
- ❌ 失敗／待修：
- ⏸️ 受阻／等外部條件：
- 🧪 未驗證：
```
