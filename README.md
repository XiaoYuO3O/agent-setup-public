# AntiGravity 2 懶人包 × 五層工程全技能單一事實源

統一納管 **32 個跨 Agent 通用 Skills**（含基礎建置懶人包、工作流閉環、簡報自動化、AI 短片製片、本機影音轉錄、無 Bot 會議筆記查詢、Gemini 智慧路由、論文調研、圖文解說與五層工程驗收／規則維護）與可複用的**專案初始化骨架、Harness 門禁範本與檢核腳本**。每個主題獨立、按需載入（Progressive Disclosure），並將 Claude 專用設定隔離於 `templates/` 平台適配層，不污染共用核心。

## 快速開始（雙情境入口）

### 🤖 情境 A｜給其他 AI Agent 一鍵複製整套架構（新使用者）
如果你拿到這個 GitHub Repo，想在自己的電腦複製同一套 **32 顆跨 Agent 技能 ＋ 五層工程範本 ＋ 個人化全域規則**，只需把本 Repo 網址貼給你的 AI Agent（AntiGravity / Claude Code / Codex / OpenCode）並說：

> **「請 clone 這個 repo，閱讀 `.agents/skills/bootstrap-pc/SKILL.md`，用模式 B 幫我檢查電腦環境、列出基礎與選配套件讓我勾選，並用 `templates/global-rules-template.md` 幫我建立屬於我自己的 AI Agent 設定。」**

Agent 會自動帶你完成：**一次總體檢 → 勾選基礎＋需要的 Skill 套件 → 批次安裝 → 複製 32 顆技能與專屬全域規則 → 集中瀏覽器登入 → 直接開始 `rdq` 與 `init-project`**。

### 💻 情境 B｜手動 clone（本人換機或開發維護）
```bash
git clone https://github.com/XiaoYuO3O/agent-setup-public.git agent-setup
cd agent-setup
# 僅預覽本機 4 個 Agent 技能目錄同步（可加上 --apply 正式寫入）
python3 scripts/sync_skills.py --local-only
```

輸入 `/skills` 應看到對應技能清單。只選當下任務需要的技能，不要一次安裝所有外部服務。

## 技能總表（共 32 顆，單一真理來源 `.agents/skills/`）

| 編號 | 技能 | 用途 |
|---|---|---|
| 00 | `00-env-setup` | 環境快篩 |
| 00A | `00-install-all` | 全包檢查清單，不自動大量安裝 |
| 01 | `01-notebooklm` | NotebookLM 連接規劃與診斷 |
| 02 | `02-essentials` | 新手必要工具 |
| 03 | `03-github` | GitHub CLI |
| 04 | `04-github-obsidian` | GitHub＋Obsidian |
| 05 | `05-obsidian` | Obsidian 專案筆記 |
| 06 | `06-second-brain` | 第二大腦三層結構 |
| 07 | `07-supabase` | Supabase 最小權限連接 |
| 08 | `08-firebase` | Firebase 專案連接與上雲決策（上傳分級、專案歸屬、靜態圖表頁） |
| 09 | `09-ollama` | 本機 Ollama |
| 10 | `10-gemini` | Gemini API 安全設定與 Interactions API 規範（禁用 `generate_content`） |
| 11 | `11-workspace` | 跨平台工作區生命週期總覽（一桌三櫃 × 五層工程）＋跨 Agent 並行任務單協定與 `check_scope.py` 範圍檢核 |
| 12 | `12-draw` | 生圖工作流（AntiGravity 內建 Nano Banana 3 優先＋Interactions API 自動降級階梯） |
| 13 | `13-chezmoi` | 安全同步設定 |
| 14 | `14-stock-trading` | 股市全維度分析、點位設定與 K 線圖 |
| 15 | `15-slides` | 全能簡報自動化製作與 `check_deck.py` 程式化品管 |
| 16 | `16-ai-video` | 純雲端 Google Flow AI 短片製片全流程（編劇分鏡、Flow 生圖生片、跨平台橫直雙版組裝、獨立驗收與上架包） |
| 17 | `17-media-transcribe` | 本機離線影音轉字幕與逐字稿（faster-whisper CUDA/CPU、OpenCC 繁中、斷點續跑、按需軟／硬字幕與 Groq 備援） |
| 18 | `18-gemini-router` | Gemini API 智慧模型與費率路由器（Rule-first 分流、`--private`、預留雙 Key、預算停點、Interactions API 快速降級與專案外帳本） |
| 19 | `19-anarlog` | 無 Bot 本機會議筆記與查詢（Anarlog CLI／本機 MCP、分頁逐字稿、提案修改、純本機隱私門禁與可選 Obsidian 沉澱） |
| W1 | `rdq` | 需求探索四象限（Step 1）＋是非可判定凍結 `rubric.md`（Step 2） |
| W2 | `init-project` | 本機專案初始化（SSOT 藍圖、八步 `specs/`、選配 Harness 門禁與私有庫） |
| W3 | `start-work` | 開工：健檢、安全更新（只快轉）、摘錄交接單與駕駛艙由 `scripts/start.py` 執行，Agent 判讀後提出建議；需和 `end-work` 一起安裝 |
| W4 | `end-work` | 檢核優先收工：Agent 只寫摘要，檢查、交接單、提交推送、駕駛艙與技能同步由 `scripts/wrap.py` 執行 |
| W5 | `paper-research` | 歷年技術與論文調研（Step 3：Lite/Full 分流、時間窗＋反例、NotebookLM 3 題連發與 `verify_citations.py` 硬檢核） |
| W6 | `rubric-grader` | 獨立乾淨視窗唯讀審查官（先跑硬檢核、先列證據後評分、Loop 四道上限） |
| W7 | `weekly-harness-review` | 每週規則與 Harness 體檢掃除（200 行藍圖、外來 Skill 資安、過時規則淘汰） |
| W8 | `bootstrap-pc` | 跨平台新電腦一鍵建置與環境對齊 |
| W9 | `visual-explain` | 個人圖文解說技能（輕量七段式＋重工四張圖；圖依 Agent 以 Nano Banana 3／Interactions API 降級／內嵌視覺化／`.svg` 呈現，「請解釋」即觸發） |
| W10 | `gemini-collab-hub` | Gemini Chat／Gem × 多 Agent × Paid Tier Gemini API 統一協作入口（<= 6 MCP 工具、$20 月煞車、`--private` 隔離與 `inbox/` → `Staging` 回流） |
| W11 | `project-kickoff` | 新專案一條龍（點子 → 凍結規格 → `init-project`）：十步含可行性小實驗、本機暫存資料夾、派 AntiGravity 調研（論文／現成方案與授權／命名防撞三型）、審核與交叉比對、架構＋紅隊（最多 3 輪）、凍結後偏離登錄；並行子代理 ≤ 5、審核前額度留 25% |

## 五層工程範本與檢核工具

- **本專案凍結驗收表**：`rubric.md`（硬檢核 `H1`–`H7` ＋ 軟檢核 `S1`–`S2`）
- **核心檢核與同步腳本**：
  - `python scripts/workspace_doctor.py`：防雲端硬碟 `.git` 損毀、殘留 `.lock`、機密追蹤與唯讀遠端檢查
  - `python scripts/check_skills.py --all`：檢核全部 32 顆技能 frontmatter、五處同步 SHA-256 一致性、五份全域規則（≤ 200 行）、README 對齊、範本語法與機密掃描
  - `python scripts/sync_skills.py`（預設 `--dry-run`，確認後加 `--apply`）：安全同步至本機四處＋Google Drive 並保留 `~/.claude/skills/synced`、`.trash` 與這個 repo 沒有的技能（要刪得另外加 `--prune`）
  - `python -m unittest discover -s tests -v`：正反例與故意放錯自動化測試套件
- **可複用範本套件**：
  - `templates/project-starter/`：SSOT 藍圖（`ANTIGRAVITY.md`＋`CLAUDE.md`/`AGENTS.md` 轉接）、`specs/需求.md`、`specs/規格.md`、`rubric.md`、`handoff.md`、`scripts/workspace_doctor.py`、`scripts/run_loop.py`（四道停止條件＋假工人自檢），以及 Claude 平台適配層 `.claude/`（`settings.json`、`stop_check.py` 防死鎖 Hook、`rubric-reviewer.md` 唯讀子代理、`rules/` 條件規則）
  - `templates/kb-vault/`：三層知識庫（一桌三櫃）專屬 `rubric.md` 與 `check_kb.py`

## 共通安全線

- Windows 指令使用 PowerShell；原生 Windows 無內建沙箱，高風險執行請改於 WSL2。
- 先檢查版本與登入狀態，不直接重裝；外來 Skill／MCP 先查官方 repo、先讀內容再裝、最小權限、不用就拆。
- API key、OAuth token、Cookie、學生真實姓名不進 repo 或對話輸出。
- MCP、Browser、CLI 先唯讀驗證；寫入、公開、刪除前取得確認。
- 完成與否由程式檢核決定，不由 Agent 口頭宣布；不關閉權限確認。

本 repo 由 `codex-lazy-packs` 衍生；舊版長篇文章保留在來源 repo，本版收錄 AntiGravity 2 與跨 Agent 通用之可執行技能與五層工程範本。

MIT License
