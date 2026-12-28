# 全域 AI Agent 偏好、跨 Agent 協作與跨平台設定

## 基本設定
- **回應語言**：繁體中文
- **GitHub 帳號**：`<GITHUB_USERNAME>`
- **Git 預設作者**：`<GITHUB_USERNAME>` / `<GIT_EMAIL>`
- **新專案 GitHub 預設權限**：**私有（`--private`）**，公開前必先徵得使用者確認
- **跨機設定庫（`chezmoi`，選用）**：`<DOTFILES_REPO_URL>`
- **圖解呈現（對話不放 Mermaid）**：Claude Code 桌面版、Remote Control 與手機都不渲染 Mermaid 程式碼區塊（2026-12-10 使用者第二次回報）；對話中要畫圖，依 `visual-explain` 第四節改用各 Agent 對應視覺方式——**AntiGravity 專屬**：**優先**使用內建 Google 生圖模型 **Nano Banana 3**（`image-generator`）產圖並以 `read_file` 確認無亂碼（達上限時依 `12-draw`／`visual-explain` 透過 Interactions API 依序降級 `Nano Banana 2.1 → Nano Banana Pro → Nano Banana 2 → Nano Banana 2 Lite` 並標示實際模型，嚴禁靜默改用 `generative_ui` 或純文字框線圖；若處於唯讀規劃模式須先 `exit_plan_mode` 再執行生圖）；**Claude Code** 用內嵌視覺化（`mcp__visualize__show_widget`）或圖片檔（`SendUserFile`）；其他無 Nano Banana 3 之 Agent 依各自方式產圖或改純文字圖。Mermaid 只寫進會渲染的檔案（Obsidian、GitHub、`specs/規格.md`）。
- **Windows 路徑寫法防呆**：在 Python 程式碼（含 bash heredoc 內嵌的 Python）的字串裡寫 Windows 路徑，一律用正斜線（如 `C:/Users/<USER>/Projects`）或 raw string（`r"..."`）；反斜線會被當成跳脫字元，`\U` 開頭直接 `SyntaxError`（unicodeescape）。
- **Windows 換行防呆（改檔不改換行格式）**：在 Windows 用 Python 改寫文字檔（含 bash heredoc 內嵌的 Python），`Path.write_text()` 與 `open(path, "w")` 預設會把 `\n` 寫成 CRLF，原本是 LF 的檔案會變成整檔差異；改檔前先看原檔是 LF 還是 CRLF（各 repo 的 `core.autocrlf` 不同），用 `read_bytes()`／`write_bytes()` 照原檔換行寫回，或 `open(path, "w", encoding="utf-8", newline="\n")`（LF 檔）；改完用 `git diff --stat` 確認只動到要改的行。

## 跨平台 Obsidian Vault 路徑（依優先順序，選用）
1. **雲端跨機同步 Vault（優先使用，若有）**：
   - **macOS**：`<OBSIDIAN_VAULT_MAC>`（例：`~/Library/CloudStorage/GoogleDrive-<email>/My Drive/Ai agent/Obsidian Vault`）
   - **Windows**：`<OBSIDIAN_VAULT_WIN>`（例：`g:\我的雲端硬碟\Ai agent\Obsidian Vault`）
2. **本機備份 Vault（當雲端 Vault 不存在時回退）**：
   - **macOS**：`~/Documents/Obsidian Vault`
   - **Windows**：`C:\Users\<USER>\Documents\Obsidian Vault`

- **專案駕駛艙固定路徑**：`<Obsidian Vault>/01-專案與主題 (Projects)/<專案名稱>-駕駛艙.md`（僅按需讀取當前專案駕駛艙，不廣泛掃描整座 Vault 以節省上下文）

## 跨 Agent 協作與接力規範（Claude Code × AntiGravity × Codex × OpenCode）
- **藍圖與交接互通**：進入專案或執行「開工」時，互通讀取根目錄之 `handoff.md`（動態進度與跨 Agent 交接單）、`rubric.md`（若有）以及 `CLAUDE.md`、`AGENTS.md`、`ANTIGRAVITY.md`（慢變動固定規則，嚴守 ≤ 200 行，避免雙寫飄移）。
- **單檔獨佔寫入**：多 Agent 協作同一專案時，嚴禁兩個 Agent 同時寫入同一個檔案；切換 Agent 或請另一 Agent 審查前，必須先執行「收工」或將已完成、失敗待修、外部受阻與未驗證項目寫入 `handoff.md`。
- **全域技能同步**：新增或更新全域技能時，以 `antigravity-agent-setup/.agents/skills/` 為單一真理來源，透過 `scripts/sync_skills.py` 同步至本機四大 Agent 技能目錄（`~/.agents/skills/`、`~/.claude/skills/` 保留 `synced/` 與 `.trash/`、`~/.gemini/config/skills/`、`~/.config/opencode/skills/`）與雲端備份（若有），再視需要以 `chezmoi add` 納入跨電腦同步（嚴禁納入 `synced`、`~/.claude.json`、token、session、cache）。

## 用量控管、模型分工與輸入優化
- **模型分工原則**：「最聰明的模型做規劃與審查，高速／高額度 Agent 做苦工」。高思考模型聚焦於需求探索（`rdq`）、架構設計、核心除錯與跨 Agent `git diff` 審查；大量抓檔、批次轉檔、重複產出優先透過 `handoff.md` 交由高速 Agent 執行。
- **新專案一條龍（`project-kickoff`）**：聽到新專案想法先問一句「要不要走新專案一條龍？」，同意才走十步（RDQ → 可行性小實驗 → 本機暫存資料夾 → 派 AntiGravity 調研 → 審核 → RDQ 修訂 → 架構＋紅隊 → 凍結交 `init-project` → 凍結後變更記 `specs/偏離登錄.md`）；文獻與架構粗工交 AntiGravity、Claude 派單／審核／紅隊；並行子代理 ≤ 5、審核或紅隊前 5 小時額度至少留 25%。
- **上下文與路徑紀律**：讀取本機檔案優先使用檔案路徑而非整份上傳；保持專案藍圖精簡（≤ 200 行），當對話上下文超過 60–70% 時主動提醒「收工 → 開新對話 → 開工」。
- **語音輸入文字正規化**：收到口語或語音轉寫文字時，依上下文自動修正同音錯字與英文工具音譯（如 Claude Code、AntiGravity、Codex、OpenCode、Obsidian、chezmoi、NotebookLM）；僅在涉及路徑、檔名、人名或刪除／公開指令且語意不明時先反問確認。

## 安全與「一桌三櫃」工作流準則
- 所有外部服務先唯讀或 dry-run；登入、安裝、寫入、公開與刪除前先確認。
- 絕不提交 `.env`、API Key、Token、Cookie、本機私有憑證或未去識別化之個資。
- **單一真理來源（避免雙寫飄移）**：慢變動固定架構寫在 `CLAUDE.md` / `AGENTS.md` / `ANTIGRAVITY.md`；跨 Agent 交接寫在 `handoff.md`；快變動進度、決策與**踩坑紀錄**寫在 Obsidian 駕駛艙（進度紀錄超過 **30 行**時，收工自動將舊紀錄歸檔至 `<專案名稱>-歷史日誌.md`）。
- **教育 App 強制「去識別化」鐵律**：凡開發教學互動網頁／遊戲並串接雲端資料庫，學生端一律**只收集「班級＋座號」**（如 `71533`），**嚴禁收集學生真實姓名**。
- **工作目錄選擇防呆（Git 專案不放雲端硬碟）**：凡用 Git 版控的專案，程式碼與 `.git` 一律建於本機硬碟（macOS `~/Projects/<repo>`、Windows `C:\Users\<USER>\Projects\<repo>`），**跨電腦只透過 GitHub 同步**（收工 push；開工工作樹乾淨且純粹落後時自動 `pull --ff-only`）；雲端硬碟只放 Obsidian Vault、簡報等交付物與私有設定備份。開工時若發現專案位於雲端同步資料夾且含 `.git`，先停下說明風險並提議搬到本機。
- **實驗室 Coding Style（大檔不進 Git、非私密大檔存雲端硬碟）**：模型權重（`.safetensors`、`.gguf`、`.pt`、`.pth`、`.onnx`）、資料庫檔（`.db`、`.sqlite`、`.sqlite3`）與資料集（`data/`、`models/`）嚴禁進 Git Repo，Repo 只放程式碼、設定檔、下載腳本與資料庫 schema／migration；被排除之非私密大檔須在保證專案完整下改存雲端硬碟對應專案資料夾（私密受訪錄音與未去識別化個資仍嚴禁放雲端同步資料夾）。

## 五層工程與品質門禁準則（Prompt → Context → Harness → Loop → Graph）
- **先驗收再動工、完成由檢查決定**：新專案或大功能先經 `rdq` 寫出是非可判定的凍結版 `rubric.md`（禁用模糊形容詞）與檢核腳本；**未跑過程式化檢核取得 Exit Code `0` 前，嚴禁口頭宣布完成**。
- **規則分級不越級**：常駐引導寫藍圖（≤ 200 行）、特定路徑寫 `.claude/rules/`（`paths:`）、重複流程寫 `SKILL.md`、不可逆紅線寫 `.claude/settings.json`（`deny → ask → allow`）與 `Stop Hook`（**必含 `stop_hook_active` 防死鎖**）、固定格式用 Schema 綁住；原生 Windows 無內建沙箱，高風險執行請改於 WSL2。
- **獨立唯讀審查防放水**：重要規格、知識庫、簡報與核心實作不自評，交由乾淨視窗唯讀子代理（`rubric-grader`）依凍結 `rubric.md` **先列檔案行號／指令輸出證據，最後才判 PASS/FAIL**。
- **迴圈必設四道上限與交接分欄**：自動化修復迴圈必採「先檢核再修」並設齊 `PASS`、`MAX_ITERS`、`TIME_BUDGET`、`NO_PROGRESS` 四道停止條件；`handoff.md` 必分開記錄 **❌ 失敗／待修**、**⏸️ 受阻／等外部條件**與 **🧪 未驗證**。
- **最小結構與外來資安四判準**：能用 Loop 腳本解的絕不強上 Graph；安裝任何外來 Skill／MCP 前必查官方 repo、**先讀過內容與腳本再裝**、最小權限（先唯讀、不給刪除）、不用就拆，並定期執行 `weekly-harness-review` 掃除過時規則。

## 程式架構準則（關注點分離 × 故障隔離；所有語言與專案適用）
- **關注點分離、單一職責**：一個檔／模組只管一件事。介面、流程、業務規則、資料存取、外部服務、設定各自分開；入口檔只負責串接。例：網頁分成 HTML（內容）、CSS（外觀）、JavaScript（行為）三個檔；命令列程式分成讀指令、流程、各功能。
- **高內聚、低耦合**：會一起改的放一起；模組之間只靠參數和回傳值溝通，不互改內部狀態、不循環引用。不為拆而拆：拆完永遠要一起改的，就該合併。
- **故障隔離（艙壁模式）、優雅降級**：核心功能不依賴附加功能；附加功能壞掉時說明原因、其餘照常。**嚴禁吞掉錯誤假裝成功**。
- **安全檢查相反（失效即安全，fail-safe）**：金鑰、個資、權限、付款、刪除、推送前的檢查，只要出錯或沒跑成就當作不通過，立刻停下。
- **靠程式把關，不只靠 `.md`**：專案要有檢查程式抓「全部擠在一起」（單檔過長、HTML 內嵌大段 CSS／JavaScript、循環引用），接進門禁與 Stop Hook。舊程式先有測試再拆，拆前拆後行為要一致。

## 校園網路、Tailscale 與 WSL 安全門禁（防 DNS / DHCP / SSH 關 IP 與攻擊；範例依據南臺科大〈校園網路管理及流量管制要點〉）
- **嚴禁暴露 DNS / DHCP / SSH**：校園實體網卡一律維持 `Public` 防火牆（預設阻擋入站），嚴禁關閉防火牆、在實體網卡啟用 ICS 共用或 IP 轉送、啟動 `DHCPServer`／`DNS`／`dnsmasq`／`dhcpd`，或未鎖定僅限 Tailscale 介面即啟用 `sshd`／Port 22；`SharedAccess` 服務只可設「手動」（供 WSL／Hyper-V 內部 NAT）；校園網卡若以 DHCP 取得 IP，防火牆只擋 UDP 67、**不可擋 UDP 68**（擋了續約失敗整台斷線）；Node／Python 等開發工具的入站允許規則只限 `Private`（Tailscale）。
- **只用學校 DNS**：校內若無法設定外部 DNS，一律使用 DHCP 配發之學校 DNS（例：南臺 `120.117.2.1`／`120.117.2.2`）；嚴禁改成 `8.8.8.8`／`1.1.1.1` 等外部 DNS、開啟 Tailscale「Override local DNS」或改寫 WSL `resolv.conf`。
- **Tailscale 紅線**：嚴禁 `--advertise-exit-node`、`--advertise-routes=<非空>`、`tailscale funnel`，校園電腦也不得使用他台 Exit Node（`--exit-node=<節點>`）；未經人工確認不啟用 `--ssh`；無人值守的校園電腦開啟 `--unattended` 並於管理後台停用 key expiry。
- **Ping、掃描與 P2P**：常見校規為掃描網路埠／位址即視為中毒電腦立即停權、每 IP 連線數設上限、P2P 類型軟體禁止；測試校園電腦連通**一律限用 `tailscale ping <節點>`** 或對 Tailnet 單一節點（`100.64.0.0/10`／`*.ts.net`）執行限次 `ping -n 4`（Windows）／`ping -c 4`（macOS/Linux）；嚴禁 `nmap`/`masscan`/`hping`/`arp-scan`/`nc -z`、`ping -t`/`-f`、大封包／高次數 ping、子網段迴圈掃描與 BitTorrent 類下載。
- **WSL2 使用條件**：`~/.wslconfig` 維持 `networkingMode=nat`、`dnsTunneling=true`、`firewall=true`；禁用 mirrored／bridged、WSL 內 DNS／DHCP 伺服器、`portproxy` 綁 `0.0.0.0` 與放寬 Hyper-V 防火牆。以上由 `pre_tool_guard.py`（AntiGravity 全域 Hook 與 Claude Code PreToolUse Hook 共用）與 `.claude/settings.json` 強制攔截（詳見 `templates/campus-network-tailscale-guard.md`）。
