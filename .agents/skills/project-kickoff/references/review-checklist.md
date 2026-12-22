# 派單者審核清單（第 ⑥ 步；第 ⑧ 步架構單也照用前 3 項）

> 誰做：Claude（派單者）。審核結果寫在任務單底部「派單者驗收」，並更新 `research/spec_crosscheck.md`。
> 依據：`11-workspace/references/agent-tasks-protocol.md` 第 6、7 條（驗收由派單者做、駕駛艙由派單者更新）。

## 0. 開始條件（#11）
- [ ] 任務單 `status: done`（`python <check_scope> --list` 看得到）。
- [ ] **使用者確認交件**。不靠「一段時間沒動靜」判斷：另一個 Agent 可能提交後又繼續寫。
- [ ] `get_usage`：5 小時額度至少剩 25%；不夠就先收工，下次再審。

## 1. 範圍與檢核
- [ ] `python <check_scope> docs/agent-tasks/<任務單>.md --base <派單 commit> --accept` Exit `0`（派單者自己的修正提交若誤寫了 `task_id`，加 `--head <受派者最後一個提交>`）。
- [ ] 任務單 `acceptance` 每一條指令都 Exit `0`（自己重跑，不採信回報）。
- [ ] `scripts/check_raw.py --self-test` 仍 Exit `0`（確認檢核沒被改壞）。

## 2. 書目核對
- [ ] `python -X utf8 <paper-research>/scripts/bib_check.py --online`：
  - Exit `0`：全部相符。
  - Exit `1`：輸出列出的每個 `id_local` 都**重開原文**判斷（標題改版、作者順序、預印本 vs 正式版），結論寫進驗收紀錄。
  - Exit `2`：沒查成（連線全失敗、檔案壞掉），**不得當通過**；記 ⏸️ 受阻。
- [ ] 之後離線重跑 `bib_check.py`（不帶 `--online`）Exit `0`，確認報告涵蓋全部來源、沒過期。

## 3. 抽樣重開原文（#8）
- [ ] 至少抽 **3 篇**（優先：被 `adopt: true` 且對到關鍵規格代號的、數字最驚人的、反例），逐條核對 `key_claims` 與 `evidence` 的章節／頁碼。
- [ ] 重開時**記下頁面的更新日期**（網頁「最後更新」、文件版本、arXiv 版本號）；說明頁或支援清單常會改版，引用舊頁會判斷錯平台支援。
- [ ] **法規來源（`type: law`）全部重開核對，不算進抽樣的 3 篇**：
  - 開全國法規資料庫全文頁 `https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=<代碼>`；`LawSingle` 單條頁被 robots.txt 擋，自動抓取會失敗。
  - 核對 `law_meta.amended_date` 與條文原文；不符就改正，並記進驗收紀錄。
  - 已踩坑 2 次（2026-12-19 Voice-Access、2026-12-21 shift-pay）。
- [ ] 抽到 1 篇不符 → 再加抽 3 篇；不符超過 2 篇 → 整單退回。

## 4. 授權核對（#8）
- [ ] 每個候選模型、資料集、程式庫、模組（`type` 為 `product`／`code`／`dataset`／`model`），**由 Claude 親自重開 `license_url`** 核對授權名稱與限制（商用、改作、署名、只能參考）。
- [ ] 授權不明或查不到的**不採用**，寫進 `spec_crosscheck.md` 的「牴觸／未決」。

## 5. 與規格交叉比對：`research/spec_crosscheck.md`
逐條列 `specs/需求.md` 與 `rubric.md` 的每個代號：

| 規格／rubric 代號 | 調研證據（`id_local`） | 判定 | 建議 |
| :-- | :-- | :-- | :-- |
| S1 | D1-2、D3-1 | 支持 | — |
| R3 | D2-4 | 牴觸：門檻高於文獻常見值 | ⑦ 改門檻（標「假設」）|
| S7 | — | 未涵蓋 | 補派或接受風險 |

- 判定只用三種：**支持／牴觸／未涵蓋**。最後一段寫「要帶到第 ⑦ 步的修訂」，沒有就寫「無」。

## 6. 結論與紀錄
- [ ] 任務單底部「派單者驗收」寫：日期、上面每項的指令與 Exit Code、抽驗的 `id_local` 與頁面更新日期、授權核對結果、判定（通過／小錯已修／退回）。
- [ ] 小錯由 Claude 直接修並記錄；大錯寫退回原因，請使用者轉告 AntiGravity（同一張單最多退回 3 輪，第 3 輪後交使用者裁決）。
- [ ] 通過後更新 `handoff.md` 本單那一行與 Obsidian 駕駛艙（只由派單者更新）。
