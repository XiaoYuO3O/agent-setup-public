# `18-gemini-router` 驗收條件表（Frozen Rubric）

> **狀態**：`FROZEN — 2026-12-16`（經使用者確認後即凍結，實作與審查期間嚴禁放寬任何條目）
> **核心鐵律**：硬檢核由程式回傳 Exit Code `0` 決定；軟檢核由獨立唯讀子代理（`rubric-grader`）先列檔案行號證據再判 `PASS / FAIL`。

---

## 一、硬檢核（Deterministic — 全部須 Exit Code `0`）

- [ ] **H1（規則路由、預算停點與快速降級全過）**：執行 `python -m unittest discover -s tests -v` 取得 Exit Code `0`，涵蓋規則分流（輕量／日常／推理／深度推理）、`--private` 標記、預留雙 Key 解析（`GEMINI_PAID_API_KEY`／`GEMINI_FREE_API_KEY`／`GEMINI_API_KEY`）、`--dry-run` 預估、超門檻回傳待確認狀態碼（Exit Code `3` 且未帶 `--confirm-budget` 時不呼叫 API），以及 `429`/`503` 搭配 `retry_options.attempts == 1` 自動降級與 `401` 立即中止。
- [ ] **H2（費率表 30 天過期偵測與帳本專案外隔離）**：執行 `python -m unittest discover -s tests -v` 驗證 `references/pricing_table.json` 距校對日超過 `30` 天時回傳 `is_stale=True` 與過期提醒標記，且預設帳本寫入 `%LOCALAPPDATA%/gemini-router` 或 `~/.local/share/gemini-router`（專案目錄內零帳本檔殘留）。
- [ ] **H3（零金鑰外洩、編碼合規與零舊版 API）**：執行 `python scripts/check_skills.py --all` 與 `python scripts/workspace_doctor.py --offline` 皆取得 Exit Code `0`；全庫零硬編碼 `GEMINI_API_KEY`、零 `.env` 追蹤、通過 H6c 編碼檢核，且零 `client.models.generate_content` 或 `google-generativeai`。
- [ ] **H4（Firebase 儀表板上雲前置門禁）**：階段二網頁儀表板執行任何 Firebase 寫入或部署前，須留存 `08-firebase` 階段 0 上雲決策紀錄（含估算寫入數與使用者選定之 A/C/B 分級），且前端原始碼中零 `GEMINI_API_KEY`。

---

## 二、軟檢核（Rubric — 由獨立唯讀子代理先列證據後評分）

- [ ] **S1（技能文件與實作 100% 對齊）**：唯讀子代理逐行比對 `18-gemini-router/SKILL.md`、`references/pricing_table.json` 與 `scripts/gemini_router.py`，確認所有 CLI 旗標、Exit Code（`0`/`1`/`2`/`3`）、模型 ID、費率數字、預設門檻與路徑皆真實存在且 100% 一致（先列檔案行號證據再判 `PASS / FAIL`）。
