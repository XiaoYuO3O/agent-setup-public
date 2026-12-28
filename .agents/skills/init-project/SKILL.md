---
name: init-project
description: >-
  Initializes a new project (or backfills an existing one) by running scripts/init.py: it
  puts the repo on local disk (never in a cloud-synced folder), creates the SSOT entry files
  (ANTIGRAVITY.md <=200 lines with CLAUDE.md/AGENTS.md adapters), handoff.md, rubric.md,
  specs/, .gitignore, the dual-platform Harness gates enforced by Python and JSON
  (workspace_doctor.py, .claude/settings.json deny->ask->allow, Stop Hooks with anti-deadlock,
  .agents/hooks.json + pre_tool_guard.py), the code-structure gate (check_structure.py), the
  document map with Obsidian cards (doc_map.py, docs/MAP.md) and the Obsidian cockpit, makes
  the first commit, registers the project for start-work/end-work, and only after the user
  agrees creates a PRIVATE GitHub repo. Existing files are never overwritten.
  Use this skill when the user says 「初始化專案」, 「專案初始化」, 「建新專案骨架」,
  「補齊專案骨架」, or 「補建專案駕駛艙」. Don't use for resuming an existing project
  (use start-work) or requirement discovery interviews (run rdq first).
---

# 初始化專案（init-project）

> **核心目標**：新專案第一天就有藍圖、交接單、驗收表、文件地圖、Obsidian 駕駛艙和真的會擋的門禁。固定步驟交給 `scripts/init.py`，Agent 只負責問清楚、看預覽、回報。

## 觸發詞與邊界
- **適用觸發**：`初始化專案`、`專案初始化`、`建新專案骨架`、`補齊專案骨架`、`補建專案駕駛艙`。舊專案缺檔也適用，已經有的一律不覆蓋。
- **不適用**：需求還沒想清楚 → `rdq`；還在點子階段 → `project-kickoff`（凍結後才交到這裡）；接著做已經建好的專案 → `start-work`。

## 步驟
指令從這個技能的資料夾執行；macOS 用 `python3`。

1. **準備資料**，先從 `rdq` 結論或 `specs/需求.md` 找，沒有才問使用者：
   - 專案名稱（可中文）、英文代號（全小寫、用 `-` 連接）、一段話目標（解決誰的什麼問題、交付什麼）。
   - 規模：預設輕量；要流程圖、狀態機、獨立審查才加 `--full`。
   - 屬性，符合才加：`--edu` 教學 App（只收班級＋座號）、`--kb` 知識庫（原始資料唯讀）、`--files` 有非私密大檔要放雲端、`--loop` 自動修復迴圈、`--mcp` 專案自己的 MCP。
2. **預覽**：`python scripts/init.py <專案名稱> --repo <英文代號> --goal "<目標>" [屬性]`。什麼都不會動；把位置、會新增的檔、`[注意]` 用白話講給使用者聽。
3. **建立**：使用者說要建，就在同一行加 `--go --sign "<模型名字> <noreply@…>"`。
4. **GitHub**：先問「要不要建立私有的 GitHub repo `<帳號>/<英文代號>` 並推上去」，同意才再加 `--github` 跑一次。公開一定要另外取得同意，這支程式只會建私有的。
5. **看結束碼**
   - `0`：全部完成。
   - `1`：停下了，照 `[停下]` 的原因處理，**不要繞過**。修好後跑同樣的指令，會接著補完。
   - `3`：專案建好了，但有附加項目（駕駛艙、文件地圖、登記）沒做成；說出是哪一樣，修好後再跑一次。
   - 寫「還沒寫看什麼」時，打開 `docs/MAP.md` 把 `（待寫）` 改成一句說明再跑一次。
6. **回報**：專案在哪、放了哪些、檢查結果、駕駛艙和 GitHub 狀態、還缺什麼。下一步建議：`rdq` 寫需求和驗收條件，或 `paper-research` 查前例。

`--files` 只會把雲端資料夾寫進規則，不會建立；真的有大檔時再建 `Ai agent/<專案名稱>/`，私密錄音和沒去識別化的個資仍然不能放。

## 程式會做的事
看位置能不能放 → 在暫存資料夾做好整份骨架、填好空格 → 只把缺少的檔放進專案 → 駕駛艙和文件地圖 → 門禁檢核和程式分工檢查 → 掃金鑰和個資後第一次提交 → 工作區健檢 → 登記到開工／收工清單 →（有 `--github`）檢查全部歷史、建立私有 repo、確認是私有才推。

核心步驟出錯就停，附加項目壞了只少那一樣。各程式的分工寫在 `scripts/newproject/__init__.py`；共用零件在 `end-work` 技能裡，範本在 `antigravity-agent-setup/templates/project-starter/`，三樣都要有。

新專案一開始就有的門禁（靠 Python 和 JSON 擋，不只靠 `.md`）：

| 門禁 | 擋什麼 |
| :--- | :--- |
| `.claude/settings.json`、`pre_tool_guard.py` | 讀寫 `.env` 和金鑰、強制推送、改唯讀資料夾、校園網路紅線 |
| 兩個 `stop_check.py`（收尾 Hook） | 下面三個檢查沒過，就不能說做完 |
| `workspace_doctor.py` | 專案放在雲端硬碟、鎖定檔、機密檔被追蹤 |
| `check_structure.py` | 檔案或函式太長、HTML 塞滿 CSS／JavaScript、循環引用、吞掉錯誤；上限和舊帳只能變少 |
| `doc_map.py` | 文件沒登記、連結壞掉、從交接單走不到 |

## 紅線
- 位置：Git 專案只能放本機硬碟，嚴禁放雲端同步資料夾。
- 接手 `project-kickoff` 的資料夾時原地補齊，不搬家、不重新 `git init`、不改以前的提交。
- 不為了過關而放寬 `structure.config.json` 的上限或自己加舊帳；要改先問使用者。
- 裝外來的 Skill 或 MCP 前，先確認是官方或作者本人的 repo、讀過內容和腳本、只給最小權限、不用就拆。
- 原生 Windows 沒有指令沙箱，外部來源的程式改在 WSL2 執行。

程式不能用時（`1` 而且修不好），照 `references/manual-steps.md` 手動做。
