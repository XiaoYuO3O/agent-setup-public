# Anarlog 安裝、硬體限制與錯誤排解（`19-anarlog`）

> 改編自 `fastrepl/anarlog` 官方 `skills/anarlog/references/setup.md` 與 `errors.md`（MIT License），並補充 Windows／Intel Mac 雙機實查限制。

---

## 1. 各平台安裝與啟用 CLI（安裝前須先取得使用者確認）

| 平台 | 安裝方式 | 狀態與 CLI 說明 |
| :--- | :--- | :--- |
| **Windows 10 / 11（x64）** | 官網直接下載安裝檔（https://anarlog.so/download）；或 PowerShell 安裝 VCRedist + Microsoft Store 版 | **Beta**。直接下載版內建 CLI（安裝後位於 `%LOCALAPPDATA%\Anarlog\bin\anarlog.exe`） |
| **macOS 15+（Apple Silicon / Intel）** | `brew install --cask anarlog`，或從官網下載 DMG | 直接下載版內建 CLI（`~/.local/bin/anarlog`）；**Mac App Store 版不含 CLI**，須改從原始碼建置 |
| **Linux（Debian 13 / Ubuntu 24.04+ / Arch / AppImage / Flatpak）** | 依官方文件設定 APT / PKGBUILD / AppImage 或 Homebrew | **Beta**。Flatpak 主指令為 `anarlog-cli`，其餘為 `anarlog` |

- **在 App 內啟用 CLI**：開啟 `Anarlog → Settings → Integrations → Advanced → CLI & MCP`，點選 **Install**。
- **初始化本機資料庫**：安裝後須**開啟一次桌面 App**，讓 SQLite 資料庫建立完成；之後即使關閉桌面 App，CLI 唯讀查詢仍可正常運作（僅 `import` 匯入錄音需要桌面 App 保持開啟）。
- **從原始碼建置 CLI**（如 Mac App Store 版無內建 CLI）：
  ```bash
  git clone https://github.com/fastrepl/anarlog.git
  cd anarlog
  cargo install --locked --path apps/cli
  anarlog --version
  ```

---

## 2. 雙機硬體能力對照與分工建議

| 裝置環境 | 即時本機轉錄 | 內建 Whisper 離線轉錄 | 建議分工 |
| :--- | :--- | :--- | :--- |
| **Apple Silicon Mac（`arm64`）** | 支援（Soniqo / Apple Speech） | 支援（Metal 加速批次） | 適合即時會議筆記＋本機轉錄 |
| **Windows x86-64（含 RTX 獨顯）** | 不支援內建即時 | **CPU（AVX2 / FMA / F16C / BMI2）批次**（預設未編入 CUDA） | 會議庫管理與講者分離用 `19-anarlog`；長影片／批次／`.srt`／RTX CUDA 高速離線轉錄用 **`17-media-transcribe`** |
| **Intel Mac（`x86_64`）** | 不支援 | **不含內建 `whisper-local`**（須接本機轉錄伺服器或外部 provider） | 既有影音離線轉錄用 **`17-media-transcribe`**（CPU + `av<17`） |
| **Linux x86-64 / ARM64** | 不支援內建即時 | CPU（x86-64 需 AVX2 等指令集）批次 | 依需求與 `17-media-transcribe` 分工 |

---

## 3. 雲端功能與隱私邊界（預設維持關閉）

- **純本機模式**：不需登入帳號、不需 Pro 訂閱，資料保存在本機 SQLite 與本機音檔目錄。
- **Cloud Sync（Pro 功能）**：採加密同步，但在 Pro 方案下預設開啟且伺服器位於美國；可於 `Settings → Sync` 關閉。
- **Cloud API & Connectors（獨立開關）**：會在明確啟用後上傳「可讀快照」供遠端 OAuth MCP 讀取（`https://api.anarlog.so/mcp`），狀態與 Cloud Sync 彼此獨立；OAuth 不會解密 Cloud Sync 資料。
- **桌面 App 遙測（預設開啟，與雲端同步無關）**：安裝後請使用者到 `Settings → Privacy and data` 關閉 **Share usage data**（PostHog 使用分析與桌面 session replay）與 **Error**（錯誤與當機回報）。CLI 遙測預設關閉，不要設定 `ANARLOG_ANALYTICS`。
- **本技能規則**：未獲使用者明確同意前，一律維持純本機 `--source local`，不啟用上述雲端同步或快照上傳，也不把私密錄音放進雲端硬碟同步資料夾。

---

## 4. 常見錯誤與 CLI Exit Code 排解

### CLI Exit Code 一覽（搭配 `--json`）

| Exit Code | 含義 | 建議處置 |
| :---: | :--- | :--- |
| `0` | 成功 | 讀取 `data`（與選填 `pagination`） |
| `1` | 操作失敗（或 `doctor` 為 `ready: false`） | 保留並回報 `error.code` / `error.message`，不靜默切換來源 |
| `2` | 三種情況：查無資料（`not_found`）、**參數錯誤**（`invalid_arguments`）、`import --wait` 逾時 | **先看 `error.code`**：`invalid_arguments` 是指令打錯，修正後重跑，不可回報「查無會議」；`not_found` 才重新搜尋確認 ID；匯入逾時不代表取消，改用 `import-status` 續查 |
| `3` | 找不到本機資料庫 | 執行 `anarlog --json doctor`，請使用者先開啟一次桌面 App，或確認 `--db-path` / `ANARLOG_DB_PATH` |
| `4` | 匯出目標檔已存在 | 改用新路徑；僅在使用者核准覆蓋該精確路徑後才可加 `--force` |

- **錯誤 JSON 印在 stderr，不在 stdout**：含 `schema_version` 與 `error`（`code`／`message`／`exit_code`）；擷取輸出時兩個都要讀，stdout 空白不代表查無資料。

### `check_anarlog.py` 的 `doctor_error` 代碼

| 代碼 | 含義 | 建議處置 |
| :--- | :--- | :--- |
| `database_missing` | 找不到資料庫檔 | 請使用者先開啟一次桌面 App，或確認 `--db-path` |
| `database_open_failed` | 檔案存在但無法以唯讀開啟 | 檢查路徑是否為檔案與存取權限 |
| `schema_not_ready` | 資料庫結構與 CLI 不相容 | 更新桌面 App 與 CLI 至相容版本；不可自行執行 migration |
| `timeout`／`empty_output`／`invalid_json`／`nonzero_exit`／`unknown_status`／`not_ready` | CLI 沒有給出可判讀的結果 | 直接執行 `anarlog --json doctor` 查看原始輸出 |
| 其他（如 `invalid_arguments`、`operation_failed`） | 上游 CLI 的 `error.code` | 依上表 Exit Code 處置 |

### 典型情境處置

- **Meeting not found**：重新搜尋會議並使用回傳的真實 ID，不可猜測重試。
- **No meetings returned**：空清單僅代表該來源無符合條件的會議，不等同資料庫壞掉；未限制來源時才可檢查另一個已連線來源並標示來源標籤，不可臆測所有來源皆空。
- **Database operation failed**：確認桌面 App 與 CLI 版本相容；**嚴禁由 Agent 執行 SQL 或 migration**，也不可默默改走 Cloud 掩蓋錯誤。
- **Cloud command failed**（僅在使用者明確要求查 Cloud 時）：`unauthorized` 請使用者重新執行 `anarlog auth login`；`cloud_api_not_enabled` 提醒至桌面 App 開啟 Cloud API & Connectors；`rate_limited` 依回傳延遲重試。
- **MCP server exits**：先跑 `anarlog --json meetings --source local list` 釐清是資料庫問題還是 MCP 設定問題；確認 `command` 為 `anarlog` 且唯一必要參數為 `mcp`。
