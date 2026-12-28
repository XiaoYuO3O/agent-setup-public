# 手動建立專案（只有 `init.py` 不能用時才照這份）

先把 `init.py` 印出的原因告訴使用者。紅線和 `SKILL.md` 相同；每一步做完再做下一步。

1. **位置**：確認不在 `CloudStorage`、`我的雲端硬碟`、`My Drive`、`OneDrive`、`Dropbox`、`iCloud` 底下，也不在別的 Git 專案裡。已經有 `.git` 就沿用。
2. **骨架和門禁**：在 `antigravity-agent-setup` 執行下面的指令，只補缺少的檔。先加 `--dry-run` 看一次。
   ```bash
   python scripts/init_project_harness.py --target <專案路徑> --scale <lightweight|full>
   ```
   知識庫加 `--with-kb`，自動修復加 `--with-loop`，專案 MCP 加 `--with-mcp`。
3. **填空格**：`ANTIGRAVITY.md`、`handoff.md`、`docs/MAP.md` 裡的 `<專案名稱>`、`<repo_name>`、目標、日期；沒有大檔就刪掉「Google Drive 專案資料夾」；地圖刪掉不存在的文件。
4. **文件地圖**：照 `antigravity-agent-setup/docs/map.config.json` 的格式寫一份 `docs/map.config.json`。
5. **駕駛艙**：用範本的 `cockpit.md` 寫到 `<Obsidian Vault>/01-專案與主題 (Projects)/<專案名稱>-駕駛艙.md`；已經有的只加一行文件地圖的連結。沒有 Obsidian 庫就在 `handoff.md`「🧪 未驗證」註明等補建。
6. **更新卡片**：在專案裡執行 `python scripts/doc_map.py --cards`。
7. **第一次提交**：`git init -b main`（還沒有 `.git` 才做）→ `git status` 確認沒有機密檔 → 只加自己放的檔 → 提交。
8. **檢查**：`workspace_doctor.py`、`check_structure.py`、`init_project_harness.py --verify-only` 都要是結束碼 `0`。
9. **GitHub**：使用者同意才建，一律 `gh repo create <帳號>/<英文代號> --private`；用 `gh repo view` 確認是私有才推。
10. **登記**：在 `~/.wrapup/projects.json` 加一筆，格式見 `end-work` 技能的 `references/projects.example.json`。
