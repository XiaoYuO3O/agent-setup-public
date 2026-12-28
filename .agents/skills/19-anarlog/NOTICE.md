# 來源與授權標註（`19-anarlog`）

本技能改編並擴充自以下開源專案，依原授權條款標示來源與客製化內容：

## 1. 上游來源

1. **[fastrepl/anarlog](https://github.com/fastrepl/anarlog)**（`skills/anarlog/`：`SKILL.md` 與 `references/cli.md`、`mcp.md`、`setup.md`、`errors.md`）
   - **授權**：MIT License（`Copyright (c) 2023-present Fastrepl, Inc.`，全文見第 3 節）
   - **適用範圍**：Anarlog CLI／本機 MCP 指令契約、分頁查詢上限、提案審核機制、本機錄音匯入流程與錯誤碼說明。
   - **授權邊界備註**：Anarlog 社群應用程式與 CLI／MCP 為 MIT 授權；該專案 `enterprise/` 目錄為商業授權元件，本技能未引用亦不包含任何 `enterprise/` 程式碼。

## 2. 本版改編與客製化項目

- **繁體中文在地化與觸發詞**：改寫為繁體中文文件，補齊中文觸發詞與負向邊界（明確與 `17-media-transcribe`、`05-obsidian`、`06-second-brain`、`15-slides`、`paper-research` 分流）。
- **純本機隱私門禁強化**：預設鎖定 `--source local`，明示 CloudSync（Pro 預設開啟、美國伺服器）與 Cloud API & Connectors 的資料邊界；匯入錄音前強制提醒確認 provider 為本機模式。
- **MCP 分層掛載對齊**：預設改採 `anarlog --json ...` CLI 優先以節省 Context Window，本機 stdio MCP 改為專案級 `.mcp.json` 按需掛載。
- **雙機硬體差異補註**：依實際查核上游 `apps/desktop/Cargo.toml` 與 `README.md`，補入 Windows x86-64（Beta、CPU AVX2 批次、無 CUDA）、Intel Mac `x86_64`（不含內建 `whisper-local`）與 Apple Silicon（支援即時轉錄與 Metal Whisper）之明確限制。
- **Obsidian 沉澱與去識別化門禁**：新增可選沉澱流程，防止未去識別化的私密逐字稿／個資／學生真實姓名進入 Google Drive 雲端同步 Vault。
- **跨平台唯讀診斷腳本與測試**：新增零依賴 `scripts/check_anarlog.py`（支援 `--json`、`--binary`、`--db-path`、`--self-test` 與 UTF-8 跨平台編碼防呆）及對應單元測試。

## 3. 上游 MIT 授權全文（`fastrepl/anarlog` `LICENSE`）

```text
MIT License

Copyright (c) 2023-present Fastrepl, Inc.

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
