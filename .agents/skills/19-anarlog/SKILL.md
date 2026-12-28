---
name: 19-anarlog
description: >-
  Query local Anarlog meetings, notes, summaries, transcripts, participants, action items,
  and recurring history, stage edit proposals, or import local recordings via CLI/MCP with
  local-first privacy gates and optional de-identified Obsidian sinking. Use when the user
  asks about meeting notes, transcripts, summaries, action items, or Anarlog ("查會議記錄",
  "開會筆記", "會議逐字稿", "會議摘要", "會議行動項", "跨次會議", "匯入會議錄音", "anarlog",
  "meeting notes"). Don't use for batch video/audio transcription, SRT subtitles, subtitle
  burning, OpenCC Traditional Chinese, or CUDA offline transcription (use 17-media-transcribe),
  standalone Obsidian cockpit setup (use 05-obsidian), or slide decks (use 15-slides).
---

# Anarlog 無 Bot 本機會議筆記與查詢（`19-anarlog`）

> **核心目標**：整合開源、本機優先的會議筆記工具 **Anarlog**（`fastrepl/anarlog`，MIT 授權），提供 **純本機優先** 的會議記錄查詢、200–500 字分頁逐字稿讀取、人類審核制修改提案與本機錄音匯入，並可按需將去識別化後的精簡決策與行動項沉澱至 Obsidian 第二大腦／專案駕駛艙。

## 觸發詞與負向邊界

- **適用觸發**：`查會議記錄`、`開會筆記`、`會議逐字稿`、`會議摘要`、`會議行動項`、`跨次會議`、`匯入會議錄音`、`anarlog`、`meeting notes`
- **負向邊界（不適用情境）**：
  - 既有影片／音檔批次轉錄、`.srt` 時間軸字幕、燒錄軟／硬字幕、OpenCC 台灣繁體轉換或 RTX CUDA 高速離線轉錄 → 使用 `17-media-transcribe`
  - 建立或重整 Obsidian Vault、三層第二大腦結構或專案駕駛艙 → 使用 `05-obsidian` / `06-second-brain`
  - 製作簡報或講稿 → 使用 `15-slides`
  - 論文、專利與技術文獻調研 → 使用 `paper-research`

---

## 1. 安全與純本機隱私門禁（必守）

1. **預設鎖定純本機（`--source local`）**：
   - 本機查詢不需 Cloud 登入、不需 Pro 訂閱，也不會開啟對外連接埠。
   - **嚴禁靜默切換至 `--source cloud`**；未經使用者明確確認，不得登入 Cloud 或開啟 CloudSync／Cloud API & Connectors（Anarlog 託管雲端位於美國，Pro 方案預設開啟 CloudSync）。
   - **每條 `meetings` 指令都要明寫 `--source local`**：省略時來源可能被環境變數 `ANARLOG_SOURCE` 改成 `cloud`／`auto`，不可依賴預設值。
   - 若本機資料庫發生權限、相容性或操作錯誤，須直接回報錯誤原因，禁止改走雲端掩蓋問題。
2. **嚴禁直碰 SQLite 資料庫**：
   - 絕不直接以 `sqlite3` 或任何檔案讀寫方式查詢／修改 `app.db`；一律透過 `anarlog` CLI（Flatpak 環境為 `anarlog-cli`）或 `anarlog mcp` 操作，由官方工具維護 schema 相容性。
3. **CLI 優先，避免常駐全域 MCP**：
   - 依「MCP 分層掛載原則」，預設使用 `anarlog --json ...` CLI 查詢，不將 11+ 個工具常駐掛入全域 MCP 以節省 Context Window。
   - 僅在特定專案需要高頻互動時，於專案根目錄 `.mcp.json` 按需掛載（設定範例與單場隔離 `--meeting` 用法詳見 `references/cli-mcp.md`）。
4. **事實落地與來源標示（零捏造）**：
   - 只引用工具實際回傳的會議標題、日期、`meeting_id` 與內容；**嚴禁猜測 ID 或憑對話上下文編造會議**。
   - 回答時明確標示資料來源為 `local` 或 `cloud`，不混併兩邊結果；空結果僅代表該來源查無匹配。
   - **不將 `updated_at` 誤報為同步或上傳時間**；僅在工具回傳同步狀態時才描述 freshness，否則註明未知。
5. **寫入、匯出與匯入安全煞車**：
   - 修改摘要或備忘錄一律走提案機制（`proposals create`／`propose_*_edit`），**由使用者本人在桌面 App 套用或拒絕**，Agent 不得宣稱會議已變更。
   - 執行 `export` 前若目標檔已存在，**未獲使用者針對該精確路徑明確核准，嚴禁加上 `--force`**。
   - 執行 `import` 本機錄音前，先確認兩件事：① **新版桌面 App 已開啟**並指向同一資料庫；② App 內設定的轉錄與摘要 provider 為**本機模式**（若設為付費／雲端 provider，音檔會被外送並可能產生費用），並提醒使用者先確認授權。
   - **嚴禁執行 `meetings delete`**（永久刪除會議、逐字稿與錄音）與 `meetings initialize-managed`；`meetings hold-export` 會繞過分頁輸出整場原始資料，同樣不使用。使用者要刪除會議時，請其本人在桌面 App 操作。
6. **桌面 App 遙測**：使用分析與錯誤回報預設開啟，使用者安裝後須提醒其本人關閉（步驟見 `references/setup-errors.md` 第 3 節）。

---

## 2. 環境診斷與安裝指引（先唯讀）

執行任何查詢前，先呼叫跨平台唯讀診斷腳本 `scripts/check_anarlog.py`（`<skill_dir>` 為本技能目錄，例如 `~/.gemini/config/skills/19-anarlog` 或 repo 內 `.agents/skills/19-anarlog`）：

```powershell
# Windows / PowerShell
python "<skill_dir>\scripts\check_anarlog.py"
# 機器可讀 JSON（供流程判定）
python "<skill_dir>\scripts\check_anarlog.py" --json
```

```sh
# macOS / Linux
python3 <skill_dir>/scripts/check_anarlog.py --json
```

- **Exit Code**：`0` = CLI 已安裝且 `doctor` 回報 `ready: true`；`1` = 未安裝或尚未就緒，原因看 `doctor_error`（代碼對照見 `references/setup-errors.md` 第 4 節；不輸出會議內容或憑證）。
- **本機雙機硬體提醒**（完整安裝與錯誤排解見 `references/setup-errors.md`）：
  - **Windows（Beta）**：若要取得內建 CLI（`%LOCALAPPDATA%\Anarlog\bin\anarlog.exe`），優先選官網直接下載版；x86-64 內建 Whisper 走 **CPU（AVX2）批次**，不支援 CUDA（長檔／影片轉錄請改交 `17-media-transcribe`）。
  - **Intel Mac（`x86_64`，macOS 15+）**：官方桌面版不含內建 `whisper-local`，須搭配本機轉錄伺服器或外部 provider（即時本機轉錄 Soniqo / Apple Speech 僅限 Apple Silicon）。

---

## 3. 查詢、分頁、提案與匯入 SOP

以下均以 `--source local` 與 `--json` 為主，完整參數、欄位與 MCP 對照表見 `references/cli-mcp.md`。

> **即時會議錄音由使用者本人在 Anarlog 桌面 App 操作**：CLI／MCP 沒有開始錄音的指令，Agent 只處理錄完後的查詢、提案與匯入。Windows 與 Intel Mac 沒有內建即時轉錄，Windows 內建 Whisper 為錄完後批次轉錄，Intel Mac 須另接本機轉錄伺服器或外部 provider。

1. **就緒檢查**：確認 `anarlog --json doctor` 回傳就緒（Exit `0`）；若缺資料庫，請使用者先開啟一次 Anarlog 桌面 App 初始化（之後關閉 App 仍可用 CLI 唯讀查詢）。
2. **定位會議（不猜 ID）**：
   - 先列資料夾：`anarlog --json meetings --source local folders --query "<關鍵字>"`
   - 再查會議：`anarlog --json meetings --source local list --query "<關鍵字>" --folder "<folder_path>" --limit 20 --offset 0`
   - 若多筆結果難以區分，先請使用者指定要讀哪一場。
3. **先讀摘要再讀逐字稿**：
   - 優先執行 `anarlog --json meetings --source local get <MEETING_ID>` 或 `meetings note <MEETING_ID> --kind summary`（多數問題單靠筆記、摘要、參與者與行動項即可回答）。
4. **分頁讀取逐字稿（保護 Context Window）**：
   - 執行 `anarlog --json meetings --source local transcript <MEETING_ID> --limit 200 --offset 0`
   - 每頁預設 `200` 字、上限 `500` 字；僅在證據不足時依 `pagination.next_offset` 續翻，取得足夠證據即停止，不一次匯出整場長會。
   - 若任務需要前幾次週會脈絡，再呼叫 `anarlog --json meetings --source local history <MEETING_ID> --limit 20 --offset 0`。
5. **提案修改（人類審核）**：
   - 使用 `anarlog --json proposals create --meeting <MEETING_ID> --kind summary --content "<Markdown>"` 暫存修改提案，回報 `proposal_id` 並提醒使用者至桌面 App 套用或拒絕。
6. **匯入本機錄音（須使用者明確要求＋先過隱私提醒）**：
   - 確認桌面 App 開啟、轉錄／摘要 provider 設定妥當後，使用穩定 `--request-key` 提交：
     `anarlog --json meetings --source local import "<FILE>" --request-key "<KEY>" --title "<標題>"`
   - 保存 `meeting_id` 與 `job_id`，輪詢 `anarlog --json meetings --source local import-status <JOB_ID>`，**同時檢查 `processing_status` 與 `summary_status`**（遇 `skipped_no_model` 或 `skipped_too_short` 代表未產摘要；重試必須重用同一個 `request_key`）。
   - 注意：Anarlog 匯入**不支援 `.srt` / `.vtt` 字幕檔**；需要 `.srt` 或影片壓字幕請改用 `17-media-transcribe`。

---

## 4. 可選：沉澱至 Obsidian 第二大腦／專案駕駛艙（含去識別化門禁）

1. **雲端同步紅線（必確認）**：
   - Google Drive 上的 Obsidian Vault 會逐檔同步至雲端；**嚴禁將未去識別化的私密訪談錄音、完整原始逐字稿、個人敏感個資或學生真實姓名寫入 Google Drive Vault**。
   - 僅在使用者明確確認並完成去識別化後，才可將**精簡結論**寫入雲端 Vault；高度私密內容請改存本機非同步資料夾。
2. **駕駛艙精簡寫入原則**：
   - 只把「**會議日期、關鍵決策、行動項、踩坑紀錄**」提煉成數行摘要寫入 `<Obsidian Vault>/01-專案與主題 (Projects)/<專案名稱>-駕駛艙.md`（嚴守駕駛艙進度區 ≤ 30 行規則，絕不把數千字逐字稿貼進駕駛艙）。
   - 若要保留完整去識別化會議紀錄，另存為獨立筆記並由駕駛艙連過去（詳見 `05-obsidian` / `06-second-brain`）。
3. **跨技能轉介**：
   - 若原始來源是長影片／批次課程錄影，或需要 `.srt`、硬／軟字幕燒錄、`OpenCC s2twp` 台灣繁體與 RTX CUDA 離線高速轉錄，直接轉交 `17-media-transcribe`。

---

## 5. 收尾檢核

輸出結果前逐項確認：
- [ ] 所有提及的會議標題、日期、`meeting_id`、講者與引用內容皆來自實際工具輸出，並明確標示來源（`local` / `cloud`）與 freshness 限制。
- [ ] 全程未直接存取或修改 Anarlog SQLite 檔案、未靜默切至 Cloud、未擅自使用 `--force` 覆寫匯出檔、未執行 `meetings delete`。
- [ ] 若有提案修改或匯入錄音，已回報對應 `proposal_id`（提醒人類審核）或 `meeting_id` + `job_id`（核對過 `processing_status` 與 `summary_status`）。
- [ ] 若有沉澱至 Google Drive Obsidian Vault，已完成使用者確認與去識別化，且未將長篇逐字稿塞進駕駛艙。
- [ ] 授權與上游來源聲明見 `NOTICE.md`（MIT License，`fastrepl/anarlog`）。
