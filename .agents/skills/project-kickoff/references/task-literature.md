# 調研任務單範本（三型：論文／現成方案與授權／命名與相容性防撞）

> 用途：`project-kickoff` 第 ⑤ 步，Claude 寫給 AntiGravity 的調研單。任務單協定（欄位、認領、回報、驗收）照 `11-workspace/references/agent-tasks-protocol.md`；本檔只補「調研」這類單要寫什麼。
> 實例：shift-pay 專案 `docs/agent-tasks/AG-2026-12-21-01-論文調研.md`（本機有該 repo 時可唯讀參考格式）。

## 一、選型（第 ② 步 RDQ 記下，派單時照用）
| 型別 | `--profile` | 什麼專案用 | 主要回答的問題 | 必收的 `category` |
| :-- | :-- | :-- | :-- | :-- |
| **論文** | `paper` | AI、演算法、研究型（`domain: dev` 且有模型或方法選擇；論文素材要用的） | 前人怎麼做、哪個 Baseline、數字多少、哪裡會失敗 | `survey` ≥ 1、`counterexample` ≥ 1，近年來源比例 ≥ 0.30 |
| **現成方案與授權** | `solutions` | 工具、App、外掛、模組（`dev`／`general` 想自己做之前） | 有沒有現成的、能不能用（授權）、缺什麼 | 建議收 `alternative`、`license` |
| **命名與相容性防撞** | `naming` | 創作（小說、遊戲世界觀）、模組包、品牌名、檔案格式 | 名字會不會撞到經典作品（同名同音）、相依是否齊全、版本是否相容 | 建議收 `conflict`、`dependency`、`prior_art` |

- 一個專案可以派兩張不同型別的單（例：先 `solutions` 再 `paper`），不要把兩型混在同一張。
- 三型共通：`type` 為 `product`／`code`／`dataset`／`model` 的來源**必填 `license` 與 `license_url`**；授權寫錯是常見坑（例：MIT 誤寫成 CC0；「All Rights Reserved」的模組只能參考玩法，不能拿來用）。
- 三型共通：`type: law` 的來源**必填 `law_meta`**，修正日期照抄官方全文頁原文，不得憑記憶、搜尋摘要或二手說明頁填寫。
  - 已踩坑 2 次：2026-12-19 Voice-Access 引用過時說明頁；2026-12-21 shift-pay 把勞基法修正日期寫成「115/12/11」，實際是 113/07/31。

## 二、交件格式：`research/antigravity_raw/D<n>.json`（一個維度一個檔）
頂層欄位：`dimension`、`summary_zh`、`sources`（≥ `--min-sources` 筆）、`not_adopted`、`design_implications`（≥ 1）、`rdq_candidates`、`pitfalls`（≥ 1）。

`sources` 每筆：
| 欄位 | 規則 |
| :-- | :-- |
| `id_local` | `D<n>-<序號>`，不重複 |
| `title`、`authors`、`venue`、`year` | 照官方紀錄；`year` 為整數 |
| `type` | `paper`／`patent`／`report`／`law`／`product`／`code`／`dataset`／`model`／`work` |
| `category` | `classic`／`sota`／`survey`／`counterexample`／`benchmark`／`law`／`prior_art`／`alternative`／`license`／`conflict`／`dependency` |
| `url`、`verified_by` | `verified_by` 是官方紀錄連結（arXiv API、OpenAlex、Crossref、ACL Anthology、專利局、法規資料庫、授權頁），不是轉載 |
| `accessed` | `YYYY-MM-DD` 查閱日 |
| `adopt`、`reason_zh`、`relevance_zh` | 採用與否與理由 |
| `spec_refs` | `adopt: true` 時至少 1 個規格或 rubric 代號（例 `S3`、`R2`） |
| `key_claims` | 每條含 `text_zh` 與 `evidence`（章節／表號／頁碼）；原文沒寫就寫「原文未載」 |
| `patent_meta` | 專利必填 `number`、`assignee`、`filing_date`、`legal_status` |
| `license`、`license_url` | 見上一節 |
| `law_meta` | `type: law` 必填：`law_name`（法規名稱）、`pcode`（全國法規資料庫代碼）、`amended_date`（全文頁「修正日期」欄**照抄原文**，例「民國 113 年 07 月 31 日」）、`source_page`（全文頁網址 `https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=<代碼>`；`LawSingle` 單條頁被 robots.txt 擋，不能當核對頁）；非全國法規資料庫的法規（函釋、公告）改填發文字號與發文日期，查不到寫「原文未載」 |

`not_adopted` 每筆：`title`、`type`、`url`、`accessed`、`reason_zh`（查過沒採用也要記，日後不必重查）。

## 三、任務單範本（frontmatter 照協定）
```markdown
---
task_id: AG-YYYY-MM-DD-01
title: <專案> 調研（<型別>）
assignee: AntiGravity
requested_by: Claude Code
created: YYYY-MM-DD
status: open
claimed_at:
write_scope:
  - research/antigravity_raw/
  - research/notebooklm/
  - docs/agent-tasks/AG-YYYY-MM-DD-01-調研.md   # 只改 status、claimed_at 與底部回報
  - handoff.md                                 # 只改「📬 指派中任務」本單那一行
read_only:
  - specs/需求.md
  - rubric.md
  - experiments/結果.md
deliverables:
  - research/antigravity_raw/D1.json … D<N>.json
acceptance:
  - python -X utf8 scripts/check_raw.py --self-test
  - python -X utf8 scripts/check_raw.py --dims <N> --profile <paper|solutions|naming> --min-sources 4 --spec-refs "<S1-S9,R1-R7>"
stop:
  MAX_ITERS: 每個維度最多 3 輪
  TIME_BUDGET: 3 小時
  NO_PROGRESS: 連續 2 輪來源數沒增加就停，記為未驗證
---

# AG-YYYY-MM-DD-01：<專案> 調研（<型別>）

## 背景
（3–5 行：專案一句話任務、為什麼要查。引用規格卡代號，不貼使用者原話全文。）

## 要做的事
- 維度 D1–D<N>：每個維度一句要回答的問題（例：D1 現有開源方案、D2 授權、D3 相依與版本……）。
- 時間窗：經典不限年＋近 2–3 年（`paper` 型）。
- 用 NotebookLM 統整時，結論仍要回到原文寫 `evidence`。
- 法規（`type: law`）：開全國法規資料庫全文頁（`LawAll.aspx?pcode=<代碼>`），`law_meta.amended_date` 照抄頁首「修正日期」原文；條文內容也從同一頁抄，不用搜尋摘要或二手說明頁。

## 產出格式
照「交件格式」；一個維度一個 JSON。

## 不做的事
- 不改 `specs/`、`rubric.md`、`scripts/`；不寫駕駛艙。
- 不捏造來源；查不到的欄位寫「原文未載」。
- 提交訊息必含 `task_id`；只 `git add` write_scope 內的路徑。

## 回報（受派 Agent 填寫）
- ✅ 完成：
- ❌ 失敗／待修：
- ⏸️ 受阻／等外部條件：
- 🧪 未驗證：
```

## 四、派單前自檢（Claude）
1. `scripts/check_raw.py --self-test` Exit `0`；自己另寫的檢核也有 `--self-test`（每條規則一筆突變並斷言訊息、指定的檔不存在回 `2`、不帶參數安全回 `0`）。
2. `--spec-refs` 的代號範圍與 `specs/需求.md`、`rubric.md` 一致。
3. `python <check_scope> --static` Exit `0`；記下派單當下的 commit（第 ⑥ 步 `--accept --base` 用）。
4. `handoff.md`「📬 指派中任務」加一行；之後 Claude 自己的提交訊息**不寫** `task_id`。
