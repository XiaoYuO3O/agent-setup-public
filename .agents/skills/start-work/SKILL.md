---
name: start-work
description: >-
  Starts a work session by running a workspace health check (blocking cloud-drive .git
  corruption and stale locks), checking local and remote Git status via git fetch and
  automatically fast-forwarding (git pull --ff-only) the project repo when the working
  tree is clean and strictly behind origin (never force-merging or rebasing), then reading
  the up-to-date project blueprint/handoff/rubric/spec files and Google Drive Obsidian
  Vault project cockpit, listing cross-agent task cards (docs/agent-tasks/, with
  deterministic write-scope overlap checks via check_scope.py and claim-only-with-consent),
  reporting structured progress (separating Failed, Blocked, and Unverified items), and
  waiting for user direction.
  Use this skill when the user says 「開工」, 「專案繼續」, 「我來了」, 「上次做到哪」,
  「我們繼續」, or 「接下來」. Don't use for initializing a brand-new project
  (use init-project), wrapping up and pushing work (use end-work), or deep weekly rule
  audits (use weekly-harness-review).
---

# 開工（start-work）

> **核心目標**：接續上次的工作。健檢、同步、摘錄這些固定步驟交給 `scripts/start.py`，Agent 只負責看懂結果、提出建議，**等使用者選方向再動手**。

## 觸發詞與邊界
- **適用觸發**：`開工`、`專案繼續`、`<專案名稱> 專案繼續`、`我來了`、`上次做到哪`、`我們繼續`、`接下來`
- **不適用**：建立全新專案 → `init-project`；結束工作、寫交接並提交 → `end-work`；全面檢視規則和外來技能 → `weekly-harness-review`

## 步驟
指令從這個技能的資料夾執行；macOS 用 `python3`。

1. **跑程式**：`python scripts/start.py <專案名稱或資料夾>`。同時開好幾個 repo 就每個各跑一次。
2. **看結束碼**
   - `0`：可以開工。
   - `1`：程式沒跑成，看訊息；修不好才照 `references/manual-steps.md` 手動做。
   - `2`：有 `[阻擋]`。先跟使用者說明，**不開始寫程式**，也不要自己刪鎖定檔、搬資料夾或重新 clone。寫「更新到一半失敗」時，列出的檔是遠端的半套內容，不是使用者改的：先請使用者關掉占用檔案的程式，問過再處理，不要提交。
3. **補讀需要的原文**：程式只摘重點，每段都附行號。
   - 專案的主規則檔還沒在上下文裡，就先讀（以 `ANTIGRAVITY.md` 為主，`CLAUDE.md` 和 `AGENTS.md` 通常只是指過去）。
   - 標「📎 要遵守，一定要讀」的段落（交接單和駕駛艙都可能有），動手前照行號只讀那幾行。
   - ❌ 和 ⏸ 看到「…還有 N 條」「…下面還有 N 行」一定要讀完；其他欄和這次要做的事有關才讀。
   - 寫「沒有讀成」「沒認出」的段落，不能當成沒有內容，自己去讀原檔。
   - 不要搜尋或通讀整個 Obsidian 庫。
4. **任務單**（有印出【任務單】才看）：協定見 `../11-workspace/references/agent-tasks-protocol.md`。
   - 指派給自己而且 `open`：先問使用者要不要認領，**不自動認領**。認領只改該單的 `status: claimed`、`claimed_at`（ISO 時間）和 `handoff.md`「📬 指派中任務」那一行；改完重跑 `start.py`，範圍重疊就改回 `open` 並回報。
   - 別人 `claimed` 的單：它的 `write_scope` 這次當唯讀；要改程式碼時建議用 `git worktree` 分開。
   - 自己派出而且 `done`：列入下一步「驗收 `<task_id>`」（流程見 `end-work`）。
   - 印出「沒查成」不能當成沒有任務單，請派單者修正格式。
5. **回報**，用簡潔繁體中文分四段：
   1. **同步狀態**：有沒有自動更新、更新了什麼；沒更新的原因；`[注意]` 的項目。
   2. **上次進度**：做完什麼、重要決定和踩過的坑。
   3. **還沒結束的事**：❌ 失敗／待修、⏸ 受阻、🧪 未驗證分開列，有任務單就列出來。
   4. **建議下一步**：2～4 個編號選項。❌ 不是空的，修它就排第 1；自己認領中的任務單排最前（有 ❌ 時排第 2）；再來是現在就能驗證的 🧪。
6. **問使用者想從哪個方向開始，然後停下來等**。

## 程式會做的事
健檢（資料夾位置、`.git`、鎖定檔、專案自己的 `workspace_doctor.py`）→ 抓遠端 → 列任務單 → 摘出交接單和駕駛艙的重點 → 盤點規則檔和門禁檔。每一段各自獨立，一段壞了只少那一段並說明原因；健檢和同步例外，沒跑成就擋下。各程式的分工寫在 `scripts/startup/__init__.py`；共用零件在 `end-work` 技能裡，兩個技能要一起裝。

只有「工作樹完全乾淨、純粹落後遠端」時，程式才會自動更新（只快轉）。其他情況一律只回報。

## 紅線
- 有沒提交的檔、或本機和遠端各有新提交時，**不自動** `git merge`、`git rebase`、`git reset`、`git stash`；列出差異，等使用者決定。
- 不自動執行 `chezmoi update` 或 `chezmoi apply`，要先問。報告寫「本機改過、還沒收進設定庫」時不要建議套用，那會用舊的蓋掉新的；改建議用 `end-work` 把本機的收進去。
- 使用者選方向之前，不改專案的任何檔。
- 遠端 VM 沒有雲端硬碟或 `chezmoi` 只要註明，不算阻擋。
