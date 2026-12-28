---
name: project-kickoff
description: >-
  Guides a brand-new project from idea to frozen spec in ten steps: quota check, RDQ
  (plus private-data, external-reviewer and key user-quote questions), technical
  feasibility spike, local-only staging folder with Git, research task card for
  AntiGravity in one of three types (papers, existing solutions and licenses, naming
  and compatibility), dispatcher review with bib_check and spec cross-check, RDQ
  revision, architecture task card plus Claude red team, freeze with optional external
  approval and init-project handoff, and post-freeze change control via a deviation
  log. Hard quota thresholds; shortened path for phase N or sub-topics.
  Use when the user says 「新專案一條龍」, 「project-kickoff」, 「從點子到規格」,
  「我有一個新專案想法」, or 「凍結後要改需求」; offer it in one sentence when the user
  describes a new project idea. Don't use for resuming an existing project (use
  start-work), skeleton-only setup of an already frozen spec (use init-project), or
  single deliverables such as slide decks (use 15-slides).
---

# 新專案一條龍（`project-kickoff`：點子 → 凍結規格 → `init-project`）

> **核心目標**：新專案從點子走到凍結規格，再交給 `init-project`；凍結之後的變更也有固定出口。每個 Agent 照本技能做，不必再被叫去讀別的專案。
> **一句話分工**：Claude 想清楚、派單、審核、紅隊；AntiGravity 做調研與畫架構的粗工；使用者拍板與凍結。

## 觸發詞與邊界
- **適用觸發**：`新專案一條龍`、`project-kickoff`、`從點子到規格`、`我有一個新專案想法`、`凍結後要改需求`、`記偏離`。
- **主動提議**：使用者描述一個新專案想法時，只用一句話問「**要不要走新專案一條龍？**」；同意才走，婉拒一次就不再提。
- **不適用（負向邊界）**：
  - 既有專案接續開發 → `start-work`；規格已凍結、只要建骨架 → `init-project`。
  - 單一交付物（簡報、生圖、教材）→ `rdq` 的 Fast Align 或對應技能（`15-slides`、`12-draw`）。
- **規模分流**（看 RDQ 判定的 `project_scale`）：
  - `full`：走完十步，第 ⑤、⑧ 步派 AntiGravity 調研與畫架構。
  - `lightweight`：跳過 ⑤⑥⑦⑧，走 ① → ② →〔有技術疑點才做 ③〕→ ④ → ⑨ → ⑩。

## 共通規則（每一步都適用）
### 分工（#10：原散落在兩個專案記憶的教訓，已併入本技能）
| 角色 | 做什麼 | 不做什麼 |
| :-- | :-- | :-- |
| **Claude** | RDQ、規劃、寫任務單與交件檢核、審核、與規格交叉比對、紅隊 | 不自己做大量抓文獻、讀長 PDF、畫圖草稿這類粗工 |
| **AntiGravity** | 調研＋NotebookLM、架構與圖草稿（八步第 4 步）、大量重複產出 | 不改 `specs/需求.md`、`rubric.md`，不寫駕駛艙 |
| **使用者** | 每個拍板點選代號、凍結規格、轉交任務單 | — |
| **外部審核者**（RDQ 問到才有，#16） | 凍結前核可 | — |

- **文獻粗工交 AntiGravity**：Claude 只派單、審核、交叉比對；派單前先把交件檢核寫好（見第 ⑤ 步）。

### 額度門檻（#9，數字寫死）
- **開工先看額度**：Claude Code 用 `get_usage`（5 小時額度與上下文百分比）；AntiGravity 端沒有這個工具，略過。
- **並行子代理 ≤ 5**：曾有 10 個子代理並行 5 分鐘就用光 5 小時額度；2 個子代理讀大檔 24 分鐘吃掉 22%。
- **審核或紅隊前，5 小時額度至少留 25%**；不夠就先收工，下次再審。
- **上下文到 60–70%，或額度不夠做完下一大段，就先收工**：沒做完的寫進 `handoff.md`。

### 拍板與呈現（#15）
- 每個拍板點都給「**選項代號＋建議項**」（例：`1A／1B，建議 1A`），使用者回代號即可。
- 給使用者看的圖用圖片檔（Claude Code 用內嵌視覺化或 `SendUserFile`）；Mermaid 只寫進 `specs/規格.md`，對話不貼 Mermaid（手機與 Remote Control 不渲染）。

### 評估與檢核紀律（#7）
- 評估類專案寫 `rubric.md`、做小實驗、紅隊時，照 `references/evaluation-discipline.md`：猜多數類基線、用原值判定、平手規則事先寫死、門檻先標「假設」等開發集實驗後才定案。

---

## 十步總表
| 步 | 誰做 | 產出檔案 | 進下一步的條件 |
| :-- | :-- | :-- | :-- |
| ① 開工看額度 | Claude | 無新檔（額度數字回報在對話） | 5 小時額度夠做完 RDQ、上下文 < 60% |
| ② RDQ | Claude 問、使用者答 | 規格卡草稿（對話；④ 落盤為 `specs/需求.md`、`rubric.md`） | 草稿含 `project_scale`、`domain`、私密資料與外部審核者答案、3–5 句原話；使用者說可往下 |
| ③ 技術可行性小實驗 | Claude 設計與判讀，粗工可派 AntiGravity | `experiments/<主題>.py`、`experiments/結果.md` | 每個疑點都有「可行／不可行／改方向」結論；不可行就回 ② |
| ④ 暫存資料夾＋本機 Git | Claude | `.gitignore`、`specs/需求.md`、`rubric.md`（draft）、〔有私密資料〕6 個 Harness 檔 | 有第一個 commit、追蹤清單無 `data/`／`models/`／`.env`、`check_rdq.py` Exit `0` |
| ⑤ 派調研單 | Claude 寫單、AntiGravity 執行 | `docs/agent-tasks/AG-<日期>-<序號>-調研.md`、`scripts/check_raw.py` | 任務單 `status: done`＋使用者確認交件 |
| ⑥ 審核＋交叉比對 | Claude | `research/spec_crosscheck.md`、`research/verify/bib_report.json`、任務單底部驗收紀錄 | 驗收全過（或小錯已修並記錄）；要改規格的條目已列出 |
| ⑦ RDQ 修訂 | Claude 提案、使用者拍板 | `specs/需求.md`（`revisions` +1）、`rubric.md`（仍 draft） | 每個拍板點都有代號回覆、`check_rdq.py` Exit `0` |
| ⑧ 派架構單＋紅隊 | AntiGravity 起草、Claude 紅隊 | `specs/規格.md`、`specs/紅隊紀錄.md`、架構任務單 | 高嚴重度發現 0 條，或 3 輪後交使用者裁決 |
| ⑨ 凍結＋交 `init-project` | 使用者凍結、〔外部審核者核可〕、Claude 執行 | `specs/需求.md`（`status: confirmed`）、凍結版 `rubric.md`、〔`specs/外部核可.md`〕 | `check_rdq.py --require-confirmed` Exit `0`；外部核可已記錄（若有） |
| ⑩ 凍結後變更 | 實作中的 Agent 記錄、Claude 判斷、使用者確認 | `specs/偏離登錄.md`；影響需求時 `specs/需求.md` `revisions` +1 | 不影響需求就照登錄續做；影響就回 RDQ 重新凍結 |

---

## 各步細節

### ① 開工看額度（#9）
- **誰做**：Claude（AntiGravity 端略過 `get_usage`）。
- **做法**：呼叫 `get_usage`，回報 5 小時額度、本週額度與上下文百分比；照「額度門檻」判斷這次能做到哪一步。
- **產出檔案**：無新檔，數字只回報在對話（之後每次收工寫進 `handoff.md`）。
- **進下一步的條件**：額度夠做完一輪 RDQ，且上下文 < 60%；不夠就約下次再開始。

### ② RDQ（#3、#12、#13、#16）
- **誰做**：Claude 照 `rdq` 技能訪談；使用者回答。
- **除了 `rdq` 原本的題目，必加 3 題**：
  1. **有沒有私密資料**（照片、錄音、個資、學生資料）？有 → 第 ④ 步先裝 Harness（#12）。
  2. **有沒有外部審核者**（指導老師、主管、合作單位）？有 → 第 ⑨ 步加「外部核可」關卡（#16）。
  3. **3–5 句關鍵原話**：把使用者講到的底線（「一定要…」「絕對不要…」）照原話記進規格卡（去識別化，不放人名），第 ⑧ 步紅隊第一條就拿它檢查（#13）。
- **調研型別**：依 `domain` 與主要風險，在規格卡記下第 ⑤ 步要派哪一型（論文／現成方案與授權／命名與相容性防撞，對照表見 `references/task-literature.md`，#3）。
- **產出檔案**：規格卡與 `rubric.md` 草稿（`status: draft`）先貼在對話；第 ④ 步建好資料夾後落盤為 `specs/需求.md`、`rubric.md`。
- **進下一步的條件**：草稿含 `project_scale`、`domain`、私密資料答案、外部審核者答案、3–5 句原話、調研型別；使用者說「可以往下」。`lightweight` 且無技術疑點 → 直接到 ④。

### ③ 技術可行性小實驗（#4）
- **誰做**：Claude 設計實驗與判讀結果；大量重跑、下載模型這類粗工可派 AntiGravity；使用者提供機器。
- **何時做**：規格卡裡有「做不做得到」「多快」「相依裝不裝得起來」這類疑點才做；沒有就在規格卡寫一句「無技術疑點，略過 ③」。
- **兩型**（細節見 `references/feasibility-spike.md`）：
  - **AI 型**：本機 vs 雲端、冷啟動與熱啟動分段量、每組至少重複 3 次、先用合成資料。
  - **非 AI 型**：建置或開服煙霧測試（相依、執行環境版本、授權）。
  - 兩型都記錄**跑在哪台機器**（例：RTX 4060 Windows／Intel Mac）、日期、指令與數字。
- **產出檔案**：`<暫存資料夾>/experiments/<主題>.py`、`experiments/結果.md`（資料夾此時只建 `experiments/`，第 ④ 步才 commit；**只用合成資料**，真實資料等 ④ 的 Harness 裝好再進來）。
- **進下一步的條件**：`experiments/結果.md` 對每個疑點都寫出「可行／不可行／改方向」與依據數字；有「不可行」→ 回 ② 改規格卡。

### ④ 暫存資料夾＋本機 Git（#12）
- **誰做**：Claude。
- **位置固定**：Windows `C:\Users\USER\Projects\<英文代號>`、macOS `~/Projects/<英文代號>`；**只建本機 Git，不建 GitHub**（GitHub 等第 ⑨ 步交 `init-project` 再經確認建立）。嚴禁放雲端同步資料夾。
- **順序**：
  1. 建資料夾 → **第一個 commit 前**先寫 `.gitignore`（至少 `data/`、`models/`、`.env`、`.env.*`）。
  2. 第 ② 步答「有私密資料」→ 先跑 `python <antigravity-agent-setup>/scripts/init_project_harness.py --target <暫存資料夾> --scale full --harness-only`（macOS 用 `python3`），裝好基礎門禁，真實資料才可放進 `data/`。
  3. `git init -b main`，落盤 `specs/需求.md`、`rubric.md`（`status: draft`），連同 `experiments/` 做第一個 commit。
- **產出檔案**：`.gitignore`、`specs/需求.md`、`rubric.md`、`experiments/`；有私密資料時另有 `scripts/workspace_doctor.py`、`.claude/settings.json`、`.claude/hooks/stop_check.py`、`.agents/hooks.json`、`.agents/hooks/pre_tool_guard.py`（連同 `toolguard/`）、`.agents/hooks/stop_check.py`、`scripts/check_structure.py`（連同 `structure/`）。
- **進下一步的條件**：`git log` 有第一個 commit；`git ls-files` 不含 `data/`、`models/`、`.env`；`python <rdq>/scripts/check_rdq.py --spec specs/需求.md --rubric rubric.md` Exit `0`（rdq 的檢核腳本：`../rdq/scripts/check_rdq.py`）。`lightweight` → 直接到 ⑨。

### ⑤ 派調研單（#3、#5、#6、#11）— 只有 `full`
- **誰做**：Claude 寫單與交件檢核；AntiGravity 執行（含 NotebookLM）；使用者把單轉給 AntiGravity。
- **選型**：照第 ② 步記下的型別，用 `references/task-literature.md` 的範本寫單（三型：論文／現成方案與授權／命名與相容性防撞）。
- **派單進入條件（交件檢核先寫好，#5）**：
  1. 把 `../paper-research/scripts/check_raw.py` 複製到專案 `scripts/check_raw.py`，跑 `--self-test` Exit `0`；acceptance 寫 `python -X utf8 scripts/check_raw.py --dims <N> --profile <paper|solutions|naming> --spec-refs "<代號範圍>"`。
  2. 需要自己另寫檢核時，同樣要有 `--self-test`：**每條規則一筆故意不合格的假資料，並斷言輸出含該規則的訊息**；指定的檔案不存在回 `2`（不得當通過）。
  3. **不帶參數也要安全**（#6）：Stop Hook 會不帶參數跑 `scripts/check_*.py`；不帶參數時只驗現存檔，沒有檔就印用法回 `0`（`check_raw.py`、`bib_check.py` 已照做）。
- **任務單協定**：把 `../11-workspace/references/agent-tasks-protocol.md` 複製成 `docs/agent-tasks/README.md`；任務單 frontmatter 照協定填；寫完跑 `python <check_scope> --static`（工具：`../11-workspace/scripts/check_scope.py`），記下派單當下的 commit。
- **派單期間的寫入分工（#11）**：`research/` 歸 AntiGravity、`specs/` 歸 Claude；Claude 不寫 `write_scope` 內的檔；**派單者自己的提交訊息不得含 `task_id`**（否則驗收要加 `--head`）。
- **產出檔案**：`docs/agent-tasks/README.md`、`docs/agent-tasks/AG-<YYYY-MM-DD>-<序號>-調研.md`、`scripts/check_raw.py`、`handoff.md`「📬 指派中任務」一行。
- **進下一步的條件**：任務單 `status: done` **＋使用者確認交件**。不靠「看起來安靜了」判斷：另一個 Agent 可能提交後又繼續寫。

### ⑥ 審核＋與規格交叉比對（#8）
- **誰做**：Claude（開始前 `get_usage`，5 小時額度 ≥ 25% 才審）。
- **做法**：照 `references/review-checklist.md` 逐項做：`check_scope --accept`、acceptance 全 `0`、`bib_check.py --online`、抽 ≥ 3 篇重開原文（**記頁面更新日期**）、候選模型／資料集／模組的**授權由 Claude 重開授權頁核對**、逐條與規格交叉比對。
- **產出檔案**：`research/spec_crosscheck.md`（規格與 rubric 每一條 ↔ 調研證據：支持／牴觸／未涵蓋）、`research/verify/bib_report.json`、任務單底部「派單者驗收」紀錄。
- **進下一步的條件**：驗收全過，或小錯已由 Claude 修正並記錄；大錯退回重派（同一張單最多 3 輪）。`spec_crosscheck.md` 列出要改規格的條目後進 ⑦；沒有要改的也要寫「無」。

### ⑦ RDQ 修訂
- **誰做**：Claude 依 `spec_crosscheck.md` 提出修訂（每項給選項代號＋建議項）；使用者拍板。
- **產出檔案**：`specs/需求.md`（frontmatter `revisions` +1，來源行加一句修訂說明）、`rubric.md` 跟著改，仍維持 `status: draft`。
- **進下一步的條件**：每個拍板點都有代號回覆；`check_rdq.py --spec specs/需求.md --rubric rubric.md` Exit `0`。

### ⑧ 派架構單＋Claude 紅隊（#13、#14）— 只有 `full`
- **誰做**：AntiGravity 起草 `specs/規格.md`（流程圖、狀態機、資料契約、圖草稿；八步第 4 步）；Claude 紅隊（開始前 5 小時額度 ≥ 25%）；使用者裁決。
- **派單**：用 `references/task-architecture.md` 的範本；派單進入條件同第 ⑤ 步（交件檢核先寫好、附 `--self-test`）。交件後先照 `references/review-checklist.md` 第 0、1 節驗收（開始條件、範圍、acceptance），再開始紅隊。
- **紅隊規則**：
  - **第一條**：架構有沒有違背規格卡裡 3–5 句使用者原話的底線（照本人動機審，不只看 AntiGravity 的轉述，#13）。
  - 每輪發現編號（`R<輪>-<序號>`）並標高／中／低嚴重度；清單見 `references/task-architecture.md`。
  - **停止條件**（#14）：高嚴重度 0 條就停；**最多 3 輪**，第 3 輪後仍有高嚴重度就交使用者裁決，不再自己跑第 4 輪。
  - 要改需求或 rubric 的發現 → 回第 ⑦ 步（RDQ 修訂），不在架構裡偷改。
- **產出檔案**：`docs/agent-tasks/AG-<YYYY-MM-DD>-<序號>-架構.md`、`specs/規格.md`、`specs/紅隊紀錄.md`、給使用者看的圖（圖片檔）。
- **進下一步的條件**：最後一輪高嚴重度 0 條（或使用者裁決接受殘留項並記錄）；回 ⑦ 的項目都已修訂。

### ⑨ 凍結（可選外部核可）＋交 `init-project`（#16）
- **誰做**：使用者決定凍結；有外部審核者時由審核者核可；Claude 改狀態、跑檢核、交棒。
- **外部核可關卡**（② 答「有」才做）：給審核者的摘要每個事實都附出處（檔案行號或文獻編號），核可前不進實作；記錄核可日期、審核者角色（不寫人名）與核可的 commit。
- **產出檔案**：`specs/需求.md`（`status: confirmed`、凍結日期）、`rubric.md`（凍結聲明）、有外部審核者時 `specs/外部核可.md`。
- **進下一步的條件**：`python <rdq>/scripts/check_rdq.py --spec specs/需求.md --rubric rubric.md --require-confirmed` Exit `0`；外部核可已記錄（若有）。之後交 `init-project`（跑它的 `scripts/init.py`，先預覽再加 `--go`）：在暫存資料夾原地接手，**不覆蓋既有 Git 歷史與 `specs/`**，`full` 專案建 `docs/agent-tasks/`，經使用者確認才建私有 GitHub 並推送。

### ⑩ 凍結後變更（#1）
- **誰做**：實作中的 Agent 發現偏離就記錄；Claude 判斷影響範圍；使用者確認。
- **做法**：
  1. 實作和凍結規格不一樣（做法改了、數字改了、少做一項）→ **先停下來記** `specs/偏離登錄.md`，不悄悄改條文或檢核程式。
  2. 每筆寫：編號、日期、偏離內容、原因、影響（需求／rubric／只影響實作）、處置、使用者確認日期。
  3. **影響需求或 rubric** → 回第 ② 步重新 RDQ，依影響範圍走 ⑦ → ⑨（牽涉新技術或要補查文獻時，再加 ③⑤⑥⑧）：`specs/需求.md` `revisions` +1、`rubric.md` 跟著修、使用者確認後重新凍結。
- **產出檔案**：`specs/偏離登錄.md`；影響需求時更新 `specs/需求.md`、`rubric.md`。
- **進下一步的條件**：只影響實作 → 登錄並經使用者確認後續做；影響需求 → `check_rdq.py --require-confirmed` 重新 Exit `0` 才續做。

---

## 階段 N／子題的縮短版（#2）
- 大專案分階段（例：階段 2、3）或子題（例：UI 版面、某個子系統）各跑一輪縮短版：**② → ⑤ → ⑥ → ⑦ → ⑧ → ⑨**（沿用同一個 repo，不重建資料夾；沒有新技術疑點就不做 ③）。
- 檔名加 `-階段N`：`specs/需求-階段N.md`、`rubric-階段N.md`、`specs/規格-階段N.md`；子題用 `-<子題名>`。
- 調研或架構沒有新內容時，⑤⑧ 可略過，但要在規格卡寫一句理由。額度門檻與紅隊停止條件照舊。

## 收尾檢核（每次收工前）
- `check_rdq.py` 對本階段的 `specs/需求.md` Exit `0`（凍結後加 `--require-confirmed`）。
- 有派單時：`python <check_scope> --list` Exit `0`；`handoff.md` 分欄寫 ✅／❌ 失敗待修／⏸️ 受阻／🧪 未驗證，並寫出目前停在第幾步。
- 上下文到 60–70% 就收工，下一個對話從 `handoff.md` 記的步驟接續。

## 參考檔（按需讀，不一次全載）
| 檔案 | 什麼時候讀 |
| :-- | :-- |
| `references/evaluation-discipline.md` | 寫 `rubric.md`、設計小實驗、紅隊評估類專案（#7） |
| `references/feasibility-spike.md` | 第 ③ 步（#4） |
| `references/task-literature.md` | 第 ⑤ 步寫調研單（#3、#5） |
| `references/review-checklist.md` | 第 ⑥ 步審核（#8、#11） |
| `references/task-architecture.md` | 第 ⑧ 步架構單與紅隊（#13、#14） |
