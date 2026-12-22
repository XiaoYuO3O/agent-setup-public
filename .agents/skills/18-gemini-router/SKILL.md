---
name: 18-gemini-router
description: >-
  跨專案共用的 Gemini API 智慧模型與費率路由器（Rule-first 兩層路由、google-genai >= 3.8.0 Interactions API、
  --private 私密路線、預留雙 Key、count_tokens 預估與預算停點、retry_options.attempts=1 快速降級、
  30 天價目提醒與專案外本機帳本）。當使用者說「省錢跑 Gemini」、「智慧選模型」、「Gemini 路由」、
  「查 Gemini 花費」或寫程式需要自動切換 Gemini 模型與控預算時使用。
  Don't use for image generation (use 12-draw) or simple API key setup/migration only (use 10-gemini).
---

# Gemini API 智慧模型與費率路由器（`18-gemini-router`）

## 負向邊界（不適用情境）
- 純生圖／角色圖／底圖（優先 AntiGravity 內建 Nano Banana 3，觸頂自動降級）→ 使用 **`12-draw`**。
- 單純設定 `GEMINI_API_KEY` 或從舊版 SDK 遷移至 Interactions API → 使用 **`10-gemini`**。
- 階段二網頁儀表板上雲（Firebase Hosting／Firestore）前 → 必先執行 **`08-firebase`** 階段 0 上雲決策流程，未經使用者拍板不部署或寫入雲端。

---

## 一、規則優先（Rule-first）分流與費率表（`references/pricing_table.json`）

| 任務類型（`--task-type`） | 預設模型 ID | Standard 費率（Input / Output per 1M USD） | 免費層 / 私密策略 |
| :--- | :--- | :--- | :--- |
| `lite` / `classify` / `translate` | `gemini-3.5-flash-lite` | `$0.30` / `$2.50`（Cached `$0.03`） | 支援免費層；加 `--private` 強制走付費層 |
| `daily` / `code`（`auto` 預設） | `gemini-4-hydrogen` | `$1.50` / `$7.50`（Cached `$0.075`） | 支援免費層；加 `--private` 強制走付費層 |
| `reasoning` | `gemini-4-neon` | `$3.00` / `$15.00`（Cached `$0.15`） | 僅付費層（Paid Tier 不用於訓練） |
| `deep_reasoning` / `architecture` | `gemini-4-carbon` | `$4.00` / `$20.00`（Cached `$0.20`） | 僅付費層（Paid Tier 不用於訓練） |

- **急迫度（`--urgency`）**：`realtime` → `standard`、`batch` → `batch`、`flex` → `flex`。
- **快速降級階梯**：預設 `gemini-4-carbon → gemini-4-neon → gemini-4-hydrogen → gemini-3.5-flash-lite`，搭配 `retry_options={"attempts": 1}`（預設 `--timeout-ms 120000`）；遇 `429`/`402`/`403`/`404`/`503`/`504` 即時切換下一級，遇 `401` 或 `400 invalid_request` 立即中止。
- **30 天價目提醒**：`references/pricing_table.json` 含 `updated_at`（`2026-12-16`）與 `stale_after_days: 30`；超過 30 天時自動輸出過期提醒，請透過 `gemini-api-docs` MCP 核對更新。

---

## 二、金鑰分流、預算停點與專案外本機帳本

1. **雙 Key 預留與 `--private`**：
   - 優先序：`GEMINI_PAID_API_KEY`（付費）與 `GEMINI_FREE_API_KEY`（免費），並向下相容單一把 **`GEMINI_API_KEY`**（或 `GOOGLE_API_KEY`）。
   - 傳入 `--private`、`--prefer-paid` 或選用 Paid 限定模型（`Neon`/`Carbon`）時，**嚴格禁止回退 `GEMINI_FREE_API_KEY`**。
2. **呼叫前預算煞車（Exit Code `3`）**：
   - 預設門檻：單次 **`$0.05` USD**、每日 **`$0.50` USD**（可於本機帳本目錄 `config.json` 設定 `per_request_usd` / `daily_usd`，或傳 `--max-request-usd` / `--max-daily-usd`）。
   - 呼叫前先用 `client.models.count_tokens`（離線 `--dry-run` 採確定性估算）＋ `--expected-output-tokens`（預設 `1024`）計算預估花費；超標時回傳 **Exit Code `3`** 並暫停，須獲人類確認並補上 **`--confirm-budget`** 才繼續呼叫 API。
3. **專案外本機帳本**：
   - Windows：`%LOCALAPPDATA%/gemini-router/ledger.jsonl`
   - macOS / Linux：`~/.local/share/gemini-router/ledger.jsonl`（支援 `GEMINI_ROUTER_DATA_DIR` 或 `--ledger-dir` 覆寫；`--private` 模式僅寫 `[REDACTED:PRIVATE]` 不存 prompt 摘要）。

---

## 三、常用指令與 CLI 旗標（從任何專案皆可呼叫）

```bash
# 1) 離線預演路由、預算預估與降級階梯（不消耗任何額度）
python <skill_dir>/scripts/gemini_router.py --prompt "請協助設計高併發模組架構" --dry-run --json

# 2) 真實呼叫（需 google-genai >= 3.8.0 與環境變數金鑰）
uv run --with "google-genai>=3.8.0" python <skill_dir>/scripts/gemini_router.py --prompt "重構這段程式" --task-type reasoning --private

# 3) 查看本機帳本今日與累計花費
python <skill_dir>/scripts/gemini_router.py --summary --json
```

- **可用旗標**：`--prompt`、`--prompt-file`、`--task-type`、`--model`、`--private`、`--prefer-paid`、`--urgency`、`--expected-output-tokens`、`--system-instruction`、`--thinking-level`（`minimal`/`medium`/`high`）、`--previous-interaction-id`、`--max-request-usd`、`--max-daily-usd`、`--confirm-budget`、`--timeout-ms`、`--pricing-file`、`--ledger-dir`、`--dry-run`、`--summary`、`--json`。
- **Exit Codes**：`0`（成功 / `--dry-run` / `--summary`）、`1`（API 錯誤或降級全耗盡）、`2`（參數錯誤 / 缺金鑰 / 缺 `google-genai`）、`3`（超出預算門檻，待確認後補 `--confirm-budget`）。

---

## 四、規格參照與收尾檢核
- RDQ 規格與凍結驗收標準：`references/需求.md`、`references/rubric.md`。
- [ ] 已執行 `python <skill_dir>/scripts/gemini_router.py --dry-run --json` 與 `--summary --json` 確認無報錯且無專案內帳本殘留。
- [ ] 程式碼零硬編碼 `GEMINI_API_KEY`、全數採用 `client.interactions.create()`，且未觸發階段二前絕不部署 Firebase 儀表板。
