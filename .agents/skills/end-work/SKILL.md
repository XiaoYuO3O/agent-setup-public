---
name: end-work
description: >-
  Wraps up a work session by first running deterministic verification checks (workspace
  doctor, test suites, check_*.py scripts) so completion is decided by checks rather than
  self-claim, gating cross-agent task cards (docs/agent-tasks/: assignee write-scope
  self-check and dispatcher acceptance via check_scope.py --accept, with the dispatcher
  owning the cockpit update), updating handoff.md (explicitly separating Failed vs Blocked vs Unverified
  items) and the Google Drive Obsidian Vault project cockpit (auto-archiving when over
  30 lines), syncing modified global skills across all 5 locations and chezmoi dotfiles
  (excluding secrets/synced/cache), and committing and pushing the project repo without
  force-push.
  Use this skill when the user says 「收工」, 「下班」, 「同步」, or 「換電腦繼續做」.
  Don't use for starting a session (use start-work) or full rule hygiene audits
  (use weekly-harness-review).
---

# 收工（end-work）

> **核心目標**：**完成與否由檢查決定，不由 Agent 自己宣布**。固定步驟交給 `scripts/wrap.py`，Agent 只負責寫一份摘要，不要逐條打指令。

## 觸發詞與邊界
- **適用觸發**：`收工`、`下班`、`同步`、`換電腦繼續做`
- **不適用**：剛打開專案想知道做到哪 → `start-work`；定期掃除過時規則 → `weekly-harness-review`
- **專案有自己的收工規範時**（例如只能推功能分支、要別人核准才能併）：照那份規範，不用這支程式。

## 步驟
指令都從這個技能的資料夾執行；macOS 用 `python3`。

1. **看現況**：`python scripts/wrap.py look <專案>`。清單在 `~/.wrapup/projects.json`，格式見 `references/projects.example.json`；沒登記就先登記這個專案的檢查指令。
2. **有自己認領或派出的任務單**（`docs/agent-tasks/`）：先照 `references/manual-steps.md` 第 1 步的第 3、4 點做範圍自檢或驗收。
3. **寫摘要**到暫存資料夾，不放進 repo：

   ```markdown
   標題：fix(login): 修好登入逾時
   署名：<模型名字> <email>
   ## 完成
   - 登入逾時修好了（12 個測試過）
   ## 失敗
   ## 受阻
   ## 未驗證
   - 手機版還沒看
   ## 下一步
   ## 解決
   - 抄交接單裡已經解決的那一條其中一小段
   ```

   - 標題是 `類型(範圍): 摘要`，類型限 `feat`、`fix`、`docs`、`refactor`、`test`、`chore`。
   - 沒過的檢查寫「失敗」，等別人的寫「受阻」，改了但沒實測的寫「未驗證」，不能寫成「完成」。
   - 不寫真名、個資、金鑰、未發表的數字；摘要會進 GitHub 和 Google 雲端。
4. **先預覽**：`python scripts/wrap.py go <專案> <摘要檔> --dry`。會跑檢查，並列出要提交和不放的檔。
5. **真的收工**：拿掉 `--dry`、加 `--push`。預設只提交交接單；這次改的其他檔用 `--only <檔案…>` 列出。確定全部都是這次改的才用 `--all`。
6. **這次改過全域技能才做，而且要排在第 4 步之前**（放技能的專案會檢查各處一致，沒同步就收不了工）：`python scripts/wrap.py skills <放技能的專案> <技能…> --sign "<模型名字> <email>"`，看過預覽再加 `--go`。
7. **規則沉澱**：同一個錯第二次出現，問要不要寫進規則；同一個流程第三次重複，建議做成技能或加進這支程式。有實驗數字、架構決策或新文獻時，補進 `<專案名稱>-研究成果與論文素材.md`。
8. **回報**：檢查結果、完成／失敗／受阻／未驗證、提交號和有沒有推、駕駛艙和 iPhone 有沒有更新、下次從哪裡開始。直接用程式印出的結果，不要改寫成更好聽的說法。

## 程式會做的事
檢查 → 寫 `handoff.md` 和 `handoff-歷史.md` → 文件地圖與 Obsidian 卡片 → 掃金鑰、個資和不該上傳的檔 → 提交 → 推送（只推私有 repo）並核對 → 駕駛艙加一行 → 卡片單向複製到 iPhone。提交前任何一步沒過，會還原這次寫的檔。各程式的分工寫在 `scripts/wrapup/__init__.py`。

## 停下時怎麼辦
| 訊息 | 做法 |
| :-- | :-- |
| 檢查沒過 | 能修就修好重跑；修不好就在摘要寫「失敗」，告訴使用者，不要硬推 |
| 文件地圖沒過 | 把新文件登記進 `docs/MAP.md`，或修好壞連結 |
| 不能提交（金鑰、個資、大檔） | 移掉內容或加進 `.gitignore`；不要改檢查規則來放行 |
| 遠端比這台新 | 工作樹乾淨才 `git pull --ff-only`；有分歧就停下問使用者 |
| 不是私有 repo | 停下問使用者，公開前一定要先同意 |
| 進度超過 30 條、交接單超過 1 萬字 | 把舊紀錄原文搬到 `<專案名稱>-歷史日誌.md` 或 `handoff-歷史.md`，只搬不刪 |

## 紅線
- 不用 `git push --force`、`--no-verify`、`git stash`、`git reset --hard`，不提交 `.env`、金鑰、錄音、真名或個資。
- 公開鏡像（放技能的專案裡的 `publish_public_mirror.py`）只在使用者明確同意後執行 `--apply`。
- 遠端 VM 沒有雲端硬碟或技能資料夾時，照 `references/manual-steps.md`，並把回本機要補跑的指令寫進交接單「未驗證」。
