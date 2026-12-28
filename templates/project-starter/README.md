# 新專案標準骨架與 Harness 門禁範本（`templates/project-starter`）

> 本目錄整合「三師爸一桌三櫃」與「蔡宗憲副教授五層工程 × 專案八步實戰」，供 `init-project` 初始化新專案時複製客製（平常用 `init-project` 技能的 `init.py`，會連空格、駕駛艙、提交一起做好；只補檔案用 `scripts/init_project_harness.py`）。
> **平台適配層分離原則**：核心流程（`ANTIGRAVITY.md`、`handoff.md`、`rubric.md`、`specs/`、`scripts/`）為全 Agent 通用（AntiGravity / Claude Code / Codex / OpenCode）；`.claude/` 屬於 **Claude Code 平台適配層**，`.agents/hooks.json` 與 `.agents/hooks/` 屬於 **AntiGravity 平台適配層**。**基礎安全門禁於初始化時預設必裝（不單靠 `.md` 約束）**，進階項目（獨立審查代理、條件規則、自動迴圈、專案級 MCP）再按需選配，不污染共用核心。

## 檔案總覽與啟用時機

| 檔案路徑 | 對應層級 / 步驟 | 建議啟用方式 |
| :--- | :--- | :--- |
| `ANTIGRAVITY.md` + `CLAUDE.md` + `AGENTS.md` | Context（SSOT ≤ 200 行） | **必裝**：主規則寫於 `ANTIGRAVITY.md`，另兩檔單向轉接 |
| `handoff.md` | Context / Loop | **必裝**：區分「已完成 / ❌ 失敗待修 / ⏸️ 受阻等外部條件 / 🧪 未驗證」 |
| `specs/需求.md` | Prompt（八步 Step 1） | **必裝**：承接 `rdq` 需求規格卡 |
| `rubric.md` | Loop（八步 Step 2） | **必裝**：是非可判定驗收條件（禁用模糊詞），定案後凍結 |
| `specs/規格.md` | Context（八步 Step 4） | **完整專案必裝**（輕量專案按需）：流程圖 Mermaid → 狀態機 Mermaid → 契約 → 紅隊挑錯 |
| `docs/MAP.md` + `scripts/doc_map.py` + `scripts/docmap/` | Context（文件地圖） | **必裝**：每份 `.md` 都要登記，並產生 Obsidian 卡片和全貌圖 |
| `scripts/check_structure.py` + `scripts/structure/` | Harness（程式分工） | **必裝**：擋太長的檔和函式、HTML 內嵌程式、循環引用、吞掉錯誤；上限與舊帳在 `scripts/structure.config.json` |
| `gitignore.txt` | Harness | **必裝**：裝進專案後叫 `.gitignore` |
| `cockpit.md` | Context（Obsidian） | 由 `init-project` 填好後寫進 Obsidian，不放進專案 |
| `scripts/workspace_doctor.py` | Harness（跨平台健檢） | **必裝**：防雲端硬碟 `.git` 損毀、殘留 `.lock`、機密追蹤 |
| `.claude/settings.json` | Harness（權限門禁） | **必裝**：`deny → ask → allow` 鎖 `.env` 與唯讀目錄 |
| `.claude/hooks/stop_check.py` | Harness（Stop Hook） | **必裝**：收工前跑檢核（含 `stop_hook_active` 防死鎖） |
| `.claude/agents/rubric-reviewer.md` | Harness（獨立審查） | **完整專案必裝**（輕量專案按需）：唯讀空白視窗子代理，只挑錯不改檔 |
| `.claude/rules/readonly-assets.md` | Context（條件規則） | **知識庫專案必裝**（其餘按需）：以 `paths:` 指定路徑觸發，不佔常駐視窗 |
| `.agents/hooks.json` | Harness（AntiGravity 生命週期門禁） | **必裝**：對齊 `PreToolUse` 安全攔截與 `Stop` 收工檢核 |
| `.agents/hooks/pre_tool_guard.py` + `toolguard/` | Harness（AntiGravity `PreToolUse`） | **必裝**（資料夾要一起複製，缺了會每次都問人）：`deny → force_ask → allow` 鎖 `.env`、唯讀目錄與危險指令 |
| `.agents/hooks/stop_check.py` | Harness（AntiGravity `Stop Hook`） | **必裝**：收工前跑檢核，含 `continuationActive` 防死鎖 |
| `scripts/run_loop.py` | Loop（自動修復迴圈） | **按需**：需反覆檢核→修復時啟用（四道停止上限＋三檔稽核） |
| `.mcp.example.json` | Context / Harness（專案級 MCP） | **按需**：複製為 `.mcp.json` 掛載高工具量官方 MCP（Playwright／唯讀 GitHub），不吃全域視窗 |

## 一鍵初始化／補齊指令（絕不覆蓋既有檔案）
```bash
# 新專案初始化（補齊核心文件＋雙平台必裝 Harness 門禁；macOS 請改用 python3）
python scripts/init_project_harness.py --target <專案路徑> --scale lightweight   # 或 --scale full

# 既有專案只補齊雙平台 Harness 門禁（不產生 .md 骨架）
python scripts/init_project_harness.py --target <專案路徑> --harness-only

# 唯讀檢核專案是否已具備全部必裝 Harness 門禁
python scripts/init_project_harness.py --target <專案路徑> --verify-only
```

## 平台注意與限制
- **原生 Windows 無內建沙箱**：執行外部來源或高風險自動化指令時，請改在 **WSL2** 內執行（`.claude/settings.json` 仍可強制 `deny` 與 `ask` 攔截）。
- **Stop Hook 指令差異**：
  - Claude Code：Windows 環境請在 `.claude/settings.json` 的 hook command 使用 `python .claude/hooks/stop_check.py`，macOS 請使用 `python3 .claude/hooks/stop_check.py`。
  - AntiGravity：`hooks.json` 執行時工作目錄為 `.agents/`，故指令寫 `python hooks/pre_tool_guard.py` 與 `python hooks/stop_check.py`（macOS 請改為 `python3 hooks/...`）。
- **防過度工程**：靠引導就能守住的事寫在 `ANTIGRAVITY.md`；不可逆或高代價紅線才放 `deny` / `Stop Hook`。
