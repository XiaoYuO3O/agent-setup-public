---
name: gemini-collab-hub
description: >-
  Cross-agent hub connecting Gemini Chat/Skill thinking layer, AntiGravity/Claude Code local implementation,
  and Paid Tier Gemini API tools (<=6 MCP tools: pack_context, route_text, multimodal_run,
  deep_research, batch_eval, usage_status) with $20.00 monthly cap, --private isolation,
  and zero-manual-save clipboard/GDrive inbox -> Staging diff confirmation. Use when the user says
  「我要去問 Gemini」, 「打包給 Gemini 討論」, 「準備去跟 Gemini 構思」, 「重新更新 Gemini Skill」,
  「收 Gemini 討論」, 「確認套用提案」, or when syncing snapshots/delta briefs to Gemini, ingesting
  Gemini proposals, running Paid Tier Gemini tools via gch CLI/MCP, or coordinating cross-CLI review.
  Don't use for pure single-file edits without Gem/API orchestration, raw image generation without
  hub accounting (use 12-draw), or initializing new projects (use init-project).
---

# gemini-collab-hub 跨層協作入口技能

## 負向邊界（不適用情境）
- 單純本地程式碼小修或一般問答，無須動用 Gem 快照或 Gemini API 手腳 → 直接實作，不需呼叫本技能。
- 單純畫教材插圖／簡報底圖且不走本專案共用帳本 → 使用 **`12-draw`**。
- 單純設定本機 `GEMINI_API_KEY` 或遷移舊版 SDK → 使用 **`10-gemini`**。
- 建立全新專案骨架 → 使用 **`init-project`**。

---

## 零、前置：`gch` 位置、呼叫方式與 MCP 掛載（全域技能必讀）
`gch` 不是全域指令，實作在獨立私有庫，只裝在該 repo 的 `.venv`。以下以 `<hub_dir>` 代稱：
- **Windows**：`C:\Users\USER\Projects\gemini-collab-hub`
- **macOS**：`~/Projects/gemini-collab-hub`
- **遠端**：`https://github.com/XiaoYuO3O/gemini-collab-hub`（私有庫；新機先 `git clone` 到上述本機路徑）

1. **首次安裝（僅缺 `.venv` 時）**：於 `<hub_dir>` 執行 `python -m venv .venv` 後 `.venv/Scripts/python -m pip install -e .`（macOS 改 `.venv/bin/python`）。不安裝到全域 Python。
2. **呼叫方式（在「目標專案根目錄」執行，`--project-dir` 預設為目前目錄）**：
   - Windows：`& "<hub_dir>\.venv\Scripts\gch.exe" usage --json`
   - macOS：`<hub_dir>/.venv/bin/gch usage --json`
   - 下文所有 `gch …` 皆指上述絕對路徑；不在目標專案時改加 `--project-dir <目標專案>`（`pack`／`research`／`batch`／`usage` 支援）。
3. **MCP 掛載（按需、專案級，不放全域）**：6 支工具由 `gch mcp-serve`（stdio）提供，預設未註冊。需要時於**目標專案**根目錄 `.mcp.json` 加入（工具的 `project_dir` 預設為伺服器 CWD，即專案根目錄）：
   ```json
   { "mcpServers": { "gemini-collab-hub": {
       "command": "C:/Users/USER/Projects/gemini-collab-hub/.venv/Scripts/gch.exe",
       "args": ["mcp-serve"] } } }
   ```
   macOS 將 `command` 改為 `/Users/<使用者>/Projects/gemini-collab-hub/.venv/bin/gch`。`.mcp.json` 不得寫入任何 API Key（金鑰一律由環境變數 `GEMINI_PAID_API_KEY`／`GEMINI_FREE_API_KEY` 提供）；不用時移除以免常駐佔用 Context Window。
4. **輸出格式**：各子指令目前不論是否帶 `--json` 皆輸出 JSON；保留 `--json` 以相容未來版本。

---

## 一、四句口令與三階段零存檔流程（日常必看）

> **設計原則**：使用者只負責「跟 Gemini 聊想法」＋「回 Agent check」，中間**零手動建檔、零找資料夾**。所有快照自動依專案名分夾存放於 `gemini-collab-hub-snapshots/<專案名>/`（`gemini-collab-hub` 自身存根目錄）。

| 使用者口令（任一觸發詞） | Agent 自動執行的指令 | 產出與後續動作 |
| :--- | :--- | :--- |
| **`我要去問 Gemini：<需求>`**<br>`打包給 Gemini 討論`<br>`準備去跟 Gemini 構思` | `gch pack --mode delta --brief "<整理後的需求或問題>" --copy-prompt --json` | 產出單一 `delta-brief.md`（含需求＋Git 變動＋核心狀態）並複製提示詞至剪貼簿；附上檔案連結與提示詞讓使用者去叫 `@<專案名>-advisor` |
| **`重新更新 Gemini Skill`**<br>`大改版打包給 Gemini` | `gch pack --mode snapshot --json` | 重建完整 `gemini-skill-bundle/`（僅架構／技能／MCP 大改版時才需重傳覆蓋 Gemini Skill） |
| **`收 Gemini 討論`**<br>`從剪貼簿收 Gemini 提案` | 對話未貼文 → `gch pack --mode ingest --from-clipboard --json`<br>對話已貼文 → 經 stdin 傳給 `gch pack --mode ingest --from-stdin --json` | 自動讀入剪貼簿／貼上內容、去敏掃描、自動留底至 `inbox/` 並匯入 `.staging/` 產 Diff，接著由本機 Agent 主動對照程式碼 check |
| **`確認套用`**<br>`確認套用提案` | `gch pack --mode apply --staging-id <id> --confirm --json` | 經使用者確認後原子寫入目標檔案，並將留底檔移至 `inbox/processed/` |

### 三階段操作 SOP（Agent 必照做）
1. **階段 1（Agent → Gemini｜準備去構思）**：
   - 執行 `gch pack --mode delta --brief "<新需求>" --copy-prompt --json`（如目標專案尚未建過 Skill，改提醒或先跑 `--mode snapshot`）。
   - 回覆給使用者：**① 可點擊的 `delta-brief.md` 連結**、**② 確認已複製進剪貼簿（同時貼出程式碼區塊備用）**、**③ 一句操作指引**：「打開 Gemini 呼叫 `@<專案名>-advisor` → 拖 1 個檔 `delta-brief.md` → `Ctrl+V` 開聊。」
2. **階段 2（Gemini 端自由討論 → 按 1 下複製）**：
   - 使用者在 Gemini 來回討論後，只要對 Gemini 說「**整理成收單版**」，再點 Gemini 回覆下方的「**複製**」鈕 1 下（完全不用開記事本存 `.md`）。
3. **階段 3（Gemini → Agent｜零存檔收單與本地 Check）**：
   - 使用者回到對話講「`收 Gemini 討論`」（或順手 `Ctrl+V` 貼上）。
   - Agent 依有無貼上內容選擇 `--from-stdin` 或 `--from-clipboard` 跑 `ingest`；若只是自由討論（無 `<!-- TARGET -->`），系統會自動暫存至 `specs/proposals/<日期-主題>.md` 草稿，不拒收。
   - **主動 Check（必做）**：列出 `.staging/` Diff 摘要後，立即對照本機程式碼向使用者報告「① 與現有架構吻合處、② 潛在衝突或坑、③ 若要實作需改動哪些檔案」，等待使用者講「`確認套用`」或指示動工後才寫入。
   - 備註：手動將 `.md` 丟進 Google Drive `inbox/` 的舊流程仍完整保留，不帶 `--from-clipboard`／`--from-stdin` 即走傳統 `inbox/` 掃描。

---

## 二、六支高聚合 MCP 工具與對應 CLI（全支援 `--dry-run --json`）

| 工具名（MCP） | CLI 子指令 | 核心職責與重要安全閘門 |
| :--- | :--- | :--- |
| `pack_context` | `gch pack` | 去敏化掃描並分專案同步快照（`snapshot`）或變動簡報（`delta --brief --copy-prompt`）、剪貼簿／stdin／`inbox/` 匯入 `.staging/` 產 Diff（`ingest --from-clipboard/--from-stdin`）、人工確認後原子套用＋`.rollback/` 回滾（`apply --confirm`） |
| `route_text` | `gch route` | 承接規則路由與 Interactions API；`--private` 強制 `GEMINI_PAID_API_KEY`、`store=False`、帳本遮罩 `[REDACTED:PRIVATE]` |
| `multimodal_run` | `gch media` | PDF／音訊／影片理解與 5 階自動降級生圖；`--private` 禁用 Files API 僅允許 inline bytes |
| `deep_research` | `gch research` | A2A 6 狀態非同步長研究（`start`/`poll`/`resume`/`cancel`），Write-Ahead Intent＋冪等鍵，`--private` 互斥 Exit `2` |
| `batch_eval` | `gch batch` | Batch API 生命週期與雙向位置對調（`(A,B)`＋`(B,A)`）異質校準，`--private` 互斥 Exit `2` |
| `usage_status` | `gch usage` | 唯讀查詢共用 `ledger.jsonl` 本日／本月累計、剩餘 `$20.00` 額度與 `.jobs/` 進行中任務（豁免 Exit `3`） |

---

## 三、單一真理與半自動回流契約
1. **Gem 提案僅作草稿**：來自剪貼簿或 Google Drive `inbox/` 的提案單絕對不可直接覆寫正式規格或程式碼，必須先跑 `gch pack --mode ingest` 檢視 `.staging/<id>/diff.patch`，待人類確認後再執行 `gch pack --mode apply --staging-id <id> --confirm`。
2. **受保護路徑禁寫**：`.git/`、`.claude/`、`.agents/`、`rubric.md`、`.env*`、`scripts/workspace_doctor.py`、`scripts/check_code_hygiene.py` 一律禁止由 `inbox/` 寫入。
3. **月預算硬煞車**：全部模組共用專案外 `ledger.jsonl`＋`ledger.jsonl.lock`，達 `$16.00` 預警、達 `$20.00` 於送出請求前攔截回 Exit `3`（`poll`、`cancel`、`usage_status` 止損豁免）。

---

## 四、跨家 CLI 唯讀審查與 Git Worktree 平行隔離
1. **跨家唯讀審查（防互蓋）**：
   - 從 AntiGravity 呼叫 Claude Code 審查時，**僅限唯讀模式**：
     `claude -p --permission-mode plan --tools "Read,Grep,Glob"`
   - 純 Diff 審查進一步鎖死 `--tools ""`，經 `stdin` 傳入去敏化且設長度上限之 Diff，鎖定 `cwd=project_root`、`timeout=180`、`encoding="utf-8", errors="replace"`。
2. **Git Worktree 平行隔離**：
   - 平行修改不同模組須建於 `.worktrees/<task>`（分支 `feat/<task>`）；`.jobs/` 與 `.staging/` 透過 `git rev-parse --git-common-dir` 共用主倉庫根目錄。
   - **Windows 收尾防鎖檔**：執行 `git worktree remove` 前，必先關閉該 worktree 下所有背景程序／終端機並切回主倉庫根目錄（避免 `WinError 32`）。

---

## 五、收尾檢核（必做）
- [ ] 已執行 `gch usage --json` 確認本月累積花費未超 `$20.00` 上限且無失控預扣。
- [ ] 若有 `inbox/` 提案套用，確認已於 `.staging/` 產出 Diff 並經使用者明確 `--confirm` 執行，且 `inbox/processed/` 已歸檔。
- [ ] 若曾開啟 `.worktrees/<task>` 平行分支，確認已完成合併／審查並切回主根目錄安全清理工作樹。
- [ ] **僅在修改過 hub 本身程式碼時**：切到 `<hub_dir>` 根目錄，以 hub 的 venv 執行 `.venv/Scripts/python scripts/check_code_hygiene.py` 與 `.venv/Scripts/python -m unittest discover -s tests -v`（macOS 改 `.venv/bin/python`），確認全數 Exit `0`；**目標專案**則跑它自己的檢核（如 `scripts/workspace_doctor.py`、`check_*.py`），不要在目標專案用相對路徑呼叫 hub 的腳本。
