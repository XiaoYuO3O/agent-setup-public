# 架構任務單範本＋紅隊清單（第 ⑧ 步）

> 誰做：AntiGravity 起草 `specs/規格.md` 與圖草稿（八步第 4 步）；Claude 寫單、寫交件檢核、做紅隊；使用者裁決。
> 任務單欄位與流程照 `11-workspace/references/agent-tasks-protocol.md`；派單進入條件同第 ⑤ 步（交件檢核先寫好、附 `--self-test`）。

## 一、`specs/規格.md` 要有的四節（順序固定）
1. **流程圖**（Mermaid `flowchart`）：從使用者動作到輸出，每個方塊對到 `specs/需求.md` 的代號。
2. **狀態機**（Mermaid `stateDiagram-v2`）：含錯誤、逾時、重試、取消等非正常狀態，不只畫順利路徑。
3. **資料契約**：每個輸入輸出一張表——欄位、型別、單位、可否為空、範例值、誰寫誰讀；私密欄位標去識別化方式。
4. **紅隊挑錯紀錄**：只放連結到 `specs/紅隊紀錄.md`（紅隊由 Claude 寫，不在 AntiGravity 的寫入範圍內）。

- 給使用者看的圖另存圖片檔（`specs/圖/*.png` 或 `.svg`）；Mermaid 只留在 `specs/規格.md`。

## 二、交件檢核（Claude 派單前寫好）
在專案 `scripts/check_spec.py` 寫以下規則，並附 `--self-test`（每條規則一筆故意不合格的假文件、斷言輸出含該規則訊息；指定的檔不存在回 `2`；不帶參數時只驗現存的 `specs/規格.md`，沒有就印用法回 `0`）：
1. 四節標題都在，順序正確。
2. 至少 1 個 `flowchart` 與 1 個 `stateDiagram` 區塊。
3. `specs/需求.md` 與 `rubric.md` 的每個代號（例 `S1`–`S9`、`R1`–`R7`）在 `specs/規格.md` 至少出現一次。
4. 資料契約表每列欄位都填（型別、單位、可否為空）。
5. 不含人名與真實個資樣本（用規格卡的去識別化規則比對）。

## 三、任務單範本（只列和調研單不同的欄位）
```markdown
---
task_id: AG-YYYY-MM-DD-02
title: <專案> 架構與圖草稿
assignee: AntiGravity
requested_by: Claude Code
created: YYYY-MM-DD
status: open
claimed_at:
write_scope:
  - specs/規格.md
  - specs/圖/
  - docs/agent-tasks/AG-YYYY-MM-DD-02-架構.md
  - handoff.md
read_only:
  - specs/需求.md
  - rubric.md
  - research/spec_crosscheck.md
  - experiments/結果.md
deliverables:
  - specs/規格.md
  - specs/圖/
acceptance:
  - python -X utf8 scripts/check_spec.py --self-test
  - python -X utf8 scripts/check_spec.py specs/規格.md
stop:
  MAX_ITERS: 每輪修正最多 3 次
  TIME_BUDGET: 2 小時
  NO_PROGRESS: 連續 2 次檢核缺陷數沒減少就停，記為未驗證
---
```
- 背景段只引用規格卡代號與 3–5 句原話的「底線」摘要，不貼對話全文。

## 四、紅隊清單（Claude，每輪照順序）
| # | 檢查 | 高嚴重度的例子 |
| :-- | :-- | :-- |
| 1 | **有沒有違背規格卡 3–5 句使用者原話的底線**（照本人動機審，不只看轉述，#13） | 原話說「不能上傳照片」，架構卻把照片送雲端 |
| 2 | 規格與 rubric 每個代號都有對應設計，沒有多做規格外的功能 | rubric 硬檢核沒有任何元件負責 |
| 3 | 狀態機有錯誤、逾時、重試、取消；不會卡死 | 失敗後沒有出口 |
| 4 | 資料契約完整：型別、單位、空值、時區、編碼 | 兩端對同一欄位單位不同 |
| 5 | 私密資料：去識別化、不進 Git、不出本機（若規格卡要求） | 真實資料進了 `data/` 以外的追蹤路徑 |
| 6 | 不可逆動作（刪除、推主線、上雲、付費 API）有 hook 或權限擋、有人能喊停 | 自動上傳沒有確認步驟 |
| 7 | 和第 ③ 步小實驗結果一致（延遲、記憶體、相依版本） | 架構假設的延遲比實測快 10 倍 |
| 8 | 授權：採用的模型、資料集、模組授權允許這種用法 | 只能參考的模組被直接打包 |
| 9 | 評估類專案照 `evaluation-discipline.md` 第四節 | 沒有多數類基線、門檻未標假設 |
| 10 | 額度與成本：雲端 API 有預算上限、失敗會降級 | 重試沒有上限 |

- **嚴重度**：**高**＝違反原話底線或需求、rubric 無法通過、隱私或不可逆風險；**中**＝寫法不清會造成返工；**低**＝用字與排版。

## 五、`specs/紅隊紀錄.md` 格式與停止條件（#14）
```markdown
## 第 1 輪（YYYY-MM-DD，審 commit <hash>）
| 編號 | 嚴重度 | 位置（檔案:行） | 問題 | 建議 | 處置 |
| R1-01 | 高 | specs/規格.md:42 | … | … | 回 ⑦（改需求）／AntiGravity 修／接受 |
```
- 每輪編號 `R<輪>-<序號>`，不重複使用。
- **停止**：本輪高嚴重度 0 條就停；**最多 3 輪**，第 3 輪後仍有高嚴重度 → 列清單交使用者裁決（選項代號＋建議項），不跑第 4 輪。
- 處置為「回 ⑦」的發現：先完成 RDQ 修訂（`revisions` +1），再派下一輪架構修正。
- 每輪開始前 `get_usage`，5 小時額度 ≥ 25% 才紅隊。
