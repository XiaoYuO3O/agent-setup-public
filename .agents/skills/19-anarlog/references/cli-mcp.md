# Anarlog CLI 與 MCP 指令速查（`19-anarlog`）

> 改編自 `fastrepl/anarlog` 官方 `skills/anarlog/references/cli.md` 與 `mcp.md`（MIT License）。
> 預設一律使用 **`--source local`** 與 **`--json`**；Flatpak 環境請將 `anarlog` 換成 `anarlog-cli`。

---

## 1. 常用 CLI 指令（純本機優先）

### 就緒檢查與資料庫覆寫
```bash
anarlog --json doctor
# 若資料庫不在預設位置（僅在使用者指定時使用）：
anarlog --db-path /path/to/app.db --json meetings --source local list
anarlog --base /path/to/anarlog-data --json meetings --source local list
```

> `doctor` 回傳 `ready: false` 時 Exit Code 為 `1`，原因在 `data.database`（`exists`、`opened_read_only`、`schema_ready`、`error`）。
> 省略 `--source` 時，環境變數 `ANARLOG_SOURCE` 會決定來源，因此以下 `meetings` 指令一律明寫 `--source local`。

### 查詢資料夾、會議列表、詳細內容與筆記
```bash
# 列出本機資料夾（資料夾篩選僅限本機）
anarlog --json meetings --source local folders --query "clients"

# 搜尋會議（可搭配 --folder；不猜測 meeting_id）
anarlog --json meetings --source local list --query "planning" --limit 20 --offset 0
anarlog --json meetings --source local list --folder "Clients/ACME" --limit 20

# 讀取單場會議（含摘要、參與者、行動項與 folder_path）
anarlog --json meetings --source local get MEETING_ID

# 只讀特定筆記類型（note 或 summary）
anarlog --json meetings --source local note MEETING_ID --kind note
anarlog --json meetings --source local note MEETING_ID --kind summary

# 查同一週期性會議的歷史場次
anarlog --json meetings --source local history MEETING_ID --limit 20 --offset 0
```

### 分頁讀取逐字稿（保護 Context Window）
```bash
anarlog --json meetings --source local transcript MEETING_ID --limit 200 --offset 0
```
- `limit` 單位為**字數（words）**，預設 `200`、上限 `500`。
- 成功 JSON 含 `schema_version`、`command`、`data` 與選填 `pagination`；僅在證據不足時使用 `pagination.next_offset` 續翻下一頁，夠用即停。

### 提案修改（人類在桌面 App 審核，不直接改會議）
```bash
anarlog --json proposals list --meeting MEETING_ID
anarlog --json proposals create --meeting MEETING_ID --kind summary --content "替代的完整 Markdown 內容"
anarlog --json proposals show PROPOSAL_ID
anarlog --json proposals decline PROPOSAL_ID
```
- `proposals create` 只會暫存 pending 提案；**嚴禁宣稱會議內容已更新**，請使用者在 Anarlog 桌面 App 套用或拒絕。
- Cloud 為唯讀，提案功能僅限本機。

### 匯出完整會議（僅在使用者明確要求時使用）
```bash
anarlog meetings --source local export MEETING_ID --format markdown --output meeting.md
anarlog meetings --source local export MEETING_ID --format json --output meeting.json
```
- 輸出檔已存在時指令會拒絕覆蓋（Exit `4`）。**未經使用者對該精確路徑明確核准，嚴禁加上 `--force`**。
- 若有詞級講者資訊，Markdown 匯出會自動標示講者名稱；JSON 匯出可含選填 `speakers` 與 `speaker_context` 欄位（缺少證據時不可臆測講者姓名）。

### 匯入本機錄音檔（須桌面 App 開啟）
```bash
anarlog --json meetings --source local import "/path/to/recording.m4a" \
  --request-key "unique-stable-key" \
  --title "會議標題"
# 可選：--folder "既有資料夾"、--wait --timeout 3600

# 查詢背景處理進度
anarlog --json meetings --source local import-status JOB_ID
```
- **前置確認**：① 新版桌面 App 必須處於開啟狀態並連到同一資料庫；② 確認 App 內轉錄與摘要 provider 為本機模式（若使用雲端 provider 可能外送音檔並計費）。
- 保存回傳的 `meeting_id` 與 `job_id`；**不可把提交成功等同完成**。完成前須同時檢查 `processing_status` 與 `summary_status`（`skipped_no_model` 與 `skipped_too_short` 代表沒有產生摘要）。
- 逾時 Exit `2` 不代表工作取消；失敗後重試須**重用同一個 `request_key`**，勿默默換新 key 重複建 job。
- 不支援 `--source cloud`／`auto` 匯入，亦**不支援 `.srt` / `.vtt`**（字幕檔需求請改用 `17-media-transcribe`）。

### 禁用指令
- `meetings delete`：永久刪除會議、文件歷史、逐字稿與錄音，**Agent 一律不執行**。
- `meetings initialize-managed`、`meetings hold-export`：供企業受管錄音與保存用途，本技能不使用（後者會繞過分頁輸出整場原始資料）。

---

## 2. 選配：專案級本機 MCP 掛載

依「官方 MCP 分層掛載原則」，**不建議把 `anarlog mcp` 常駐掛入全域設定**；若某個專案需要高頻互動，才在該專案根目錄 `.mcp.json` 按需加入：

```json
{
  "mcpServers": {
    "anarlog": {
      "command": "anarlog",
      "args": ["mcp"]
    }
  }
}
```

- **單場會議隔離模式**：`anarlog mcp --meeting MEETING_ID` 僅開放該單場會議的 `get_meeting`、`get_meeting_transcript`、`propose_summary_edit`、`list_proposals`、`get_proposal`，拒絕存取其他會議／資料夾／資源（但此隔離僅限 MCP 層，不限制 Agent 其他的 shell 或讀檔工具）。
- 本機 stdio MCP 不會開啟對外連接埠，也不會把資料傳送到 Anarlog 伺服器。

### MCP 工具一覽

| 工具名稱 | 用途 |
| :--- | :--- |
| `list_meetings` | 依標題、ID 片段或週期系列搜尋會議 |
| `list_folders` | 列出本機資料夾路徑（供 `list_meetings` `folder_path` 篩選） |
| `get_meeting` | 讀取中繼資料、筆記、摘要、參與者與行動項 |
| `get_meeting_transcript` | 分頁讀取逐字稿（預設 `200` 字、上限 `500` 字） |
| `get_recurring_meeting_history` | 查詢同一週期系列的歷史會議 |
| `export_meeting` | 讀取完整會議與逐字稿（僅在小範圍讀取不足時使用） |
| `propose_summary_edit` | 暫存摘要完整替換提案（多份摘要時傳 `target_id`） |
| `propose_memo_edit` | 暫存備忘錄完整替換提案 |
| `list_proposals` | 列出暫存提案（預設 `status: pending`） |
| `get_proposal` | 檢視單一提案及其 unified `diff` |
| `decline_proposal` | 拒絕 pending 提案（已套用的提案無法拒絕） |
| `import_recording` | 匯入本機錄音建立會議（僅本機 MCP，須桌面 App 開啟與穩定 `request_key`） |
| `get_recording_import` | 依 `job_id` 查詢匯入之 `processing_status` 與 `summary_status` |

### MCP Resources（需要精簡 Markdown／純文字脈絡時使用）

- `anarlog://meetings/{meeting_id}`
- `anarlog://meetings/{meeting_id}/transcript{?offset,limit}`（預設 `200` 字、上限 `500` 字）
- `anarlog://series/{series_id}`
