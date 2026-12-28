# 校園網路 × Tailscale × WSL 安全門禁規範（防 DNS / DHCP / SSH 關 IP 與攻擊）

> **適用環境**：連接大學校園網路（以南臺科大為例：`ipapply.stust.edu.tw` 以 IP／MAC 綁定申請、網卡以 DHCP 自動取得）之 Windows／WSL 電腦，並透過 Tailscale 從校外存取。
> **核心原則**：遠端管理、連通測試與存取**只走 Tailscale 加密通道（`100.64.0.0/10`）**；校園實體網卡維持 `Public` 防火牆、零入站暴露；**只用學校 DNS**；不架 DNS／DHCP／SSH 服務、不掃描、不用 P2P。
> **最後校正**：2026-12-14 依南臺科大 114 年版法規與新機實測修正（DHCP 只擋 UDP 67、`SharedAccess` 改手動、補外部 DNS／開發工具入站／Exit Node 使用／WSL 使用條件）。

---

## 0. 學校規定依據（南臺科大，2026-12-14 查證）

| 行為 | 後果 | 出處 |
| :--- | :--- | :--- |
| 掃描網路埠或網路位址 | 視為中毒電腦，**立即停止網路使用權** | 〈校園網路管理及流量管制要點〉（114.9.22）第四點 |
| 每 IP 每 5 分鐘總連線數（flow）超過 3000 筆 | 依要點停權 | 〈網路及流量管制項目公告〉（114.8.29）第二點 |
| 中毒、被入侵後對外送病毒／攻擊封包 | 立即停權；一個月超過 10 次停權 30 天 | 要點第四點 |
| 冒用他人網路位址或使用未經授權之網路位址（含私設 DHCP 發 IP 給別台） | 停權 30 天，累犯依校規 | 要點第五點 |
| P2P 類型軟體 | **一律禁止**（教學研究需填「P2P 軟體使用申請表」） | 公告第四點、要點第六點 |
| 有線網路每 IP 單日流量超過 10 GB | 與其他過流 IP 共用 20 Mbps 至隔日零時 | 公告第三點、要點第三點 |
| 校內設定外部 DNS | **無法設定**，只能用 `120.117.2.1`／`120.117.2.2` | 圖資處「DNS 服務」頁 |
| 校外連回校內 | 官方 SSL VPN `vpn.stust.edu.tw`（教職員與在校生、僅校外 IP、4 小時自動登出、流量受校園相同限制） | 圖資處「VPN」頁 |

- **復權**：填「資訊服務申請表」經單位主管簽核，圖資處收件後 3 個工作天內處理（公告第五點）。
- **查無明文**：禁止自架 DNS／DHCP／SSH 的條文、點名 VPN／Tailscale 的條文。實務上「校園 IP 開 SSH → 被暴力破解入侵 → 對外攻擊 → 視為中毒電腦停權」才是被關 IP 的路徑。Tailscale 直連在技術上屬點對點，校規的 P2P 條文目的是保護智慧財產權（檔案分享）；若要百分之百確定，可向圖資處網路組確認。
- **來源**：<https://net.lis.stust.edu.tw/home>（DNS 服務、VPN、IP 申請）、學校法規附件 <https://my.stust.edu.tw/sys/read_attach.php?id=3327342>、<https://my.stust.edu.tw/sys/read_attach.php?id=3327338>、<https://my.stust.edu.tw/sys/read_attach.php?id=3327340>。

---

## 1. 必防高風險行為

| 風險類別 | 觸發原因 | 強制紅線 |
| :--- | :--- | :--- |
| **DNS（TCP/UDP 53）** | 自架 DNS／轉發器被掃成 Open Resolver；或手動設定外部 DNS 違反校規 | 不啟動 `DNS`、`dnsmasq`、`bind9`、`named`、`unbound`；**只用 DHCP 配發的學校 DNS**，不設 `8.8.8.8`／`1.1.1.1`；Tailscale 管理後台不開「Override local DNS」（MagicDNS 只處理 `*.ts.net`）；WSL 不改 `resolv.conf` |
| **DHCP（UDP 67/68）** | 在實體網卡啟用 ICS 共用、橋接或當 NAT 分享器，對校園網段發 IP（＝未經授權網路位址） | **所有實體網卡不得啟用 ICS 共用**、不開 IP 轉送；`SharedAccess` 服務只可「手動」（供 WSL／Hyper-V 內部 NAT 按需觸發），不可「自動」或手動啟動；防火牆只擋 **UDP 67**，**不可擋 UDP 68**（DHCP 用戶端埠，擋了續約失敗會整台斷線） |
| **SSH（TCP 22）／RDP（3389）** | 校園 IP 暴露被暴力破解，被入侵後對外攻擊而停權 | 校園網卡不開 22／3389；若要遠端，入站規則**同時綁定** `InterfaceAlias = Tailscale` 與 `RemoteAddress = 100.64.0.0/10`；未經確認不啟用 `sshd` 或 `tailscale --ssh` |
| **開發伺服器外露** | Windows 跳出「允許 node.exe／python.exe 存取網路」時勾了公用網路，`0.0.0.0` 開的服務直接對校園與外網開放 | Node、Python 等開發工具的入站允許規則**只限 `Private`（Tailscale）**；新增入站允許規則必須綁 Tailscale |
| **跳板與掃描探測** | Exit Node／Subnet Router／Funnel 穿透校網；對校園網段掃描或批量 ping | 不當 Exit Node、不宣告路由、不開 Funnel，**也不在校園電腦使用他台 Exit Node**；禁止 `nmap`/`masscan`/`hping`/`arp-scan`/`rustscan`/`nc -z`/`fping -g`、`ping -t`/`-f`、大封包、高次數與子網段迴圈 ping |
| **P2P** | BitTorrent 等點對點下載違反校規 | 不安裝／執行 qBittorrent、Transmission、Deluge、aria2 下載種子；Windows「傳遞最佳化」關閉「允許從其他電腦下載」 |

---

## 2. 從校外 Ping／連回這台電腦（核准做法）

| 做法 | 校園端要開埠嗎 | 說明 |
| :--- | :--- | :--- |
| 看 Tailscale App／管理後台裝置清單 | 不用 | 只想知道「還活著嗎」：看 online／last seen，完全不送封包 |
| `tailscale ping <節點>` | 不用 | 首選主動測試，走 WireGuard／DERP；校園出口 NAT 較難打洞，可能先走香港 DERP（約 70 ms）再自動切直連（實測 13 ms） |
| 對 Tailscale IP 限次 ping | 不用（ICMP 只對 Tailscale 開） | `ping -n 4 100.x.y.z`（Windows）／`ping -c 4 100.x.y.z`（macOS/Linux） |
| 自動心跳 | 不用 | 讓家裡常開的節點定時 `tailscale ping`，失敗才通知 |
| 學校 SSL VPN ＋ RDP | 要（需對 VPN 位址段開 ICMP／RDP） | 最官方，但 4 小時自動登出且要在校園網卡開洞，列為備案 |
| 校園網卡直接開 22／3389 | 要 | ❌ 禁止，這就是會被打、被關 IP 的作法 |

- **實驗室其他電腦**要從外面連：每台各自安裝 Tailscale；**不要**把任一台設成 Subnet Router。
- 禁止從外部對校園實體 IP 連續 ping、埠探測（`Test-NetConnection -Port 22/53/67/68`）或 SSH 嘗試；AI Agent 腳本禁止 `ping -t`（無限）、`ping -f`（flood）、`-l >= 500`、次數 `>= 20` 與網段迴圈。

---

## 3. Windows 系統端加固（系統管理員執行一次，可重複執行）

一鍵腳本：`templates/campus-network-tailscale-guard.ps1`（純 ASCII、可重複執行；自動偵測校園網卡＝IPv4 預設路由所在介面；記錄寫入 `%USERPROFILE%\campus-guard-apply.log`）：

```powershell
Start-Process powershell -Verb RunAs -Wait -ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-File','<repo>\templates\campus-network-tailscale-guard.ps1'
```

腳本動作（等同手動執行）：
1. 校園網卡設 `Public`、`Tailscale` 設 `Private`。
2. 校園網卡顯式封鎖入站：TCP 22、TCP/UDP 53、**UDP 67（不含 68）**、TCP 3389、ICMPv4 Echo；既有 `CampusGuard-Block-DHCP-In` 若含 68 會自動修正為只擋 67。
3. 只允許 Tailnet（`100.64.0.0/10`）經 `Tailscale` 介面 ping 本機（`CampusGuard-Allow-Tailscale-ICMP-In`）。
4. `node.exe`、`python*.exe`、`deno.exe`、`bun.exe` 等開發工具的入站允許規則改為只限 `Private`。
5. `SharedAccess` 設為「手動」，並逐一確認所有網卡**沒有**啟用 ICS 共用（有就關閉）。
6. 回報校園網卡 DNS（應為學校 DNS）與全部 `CampusGuard-*` 規則。

手動補做（各 1 次）：
- **Tailscale 無人值守**：`tailscale set --unattended`（或工作列圖示勾選 Run unattended），重開機後未登入也保持連線；管理後台 Machines → 該台 → **Disable key expiry**，避免 180 天後連不回來。
- **Windows 傳遞最佳化**：設定 → Windows Update → 進階選項 → 傳遞最佳化 → 關閉「允許從其他電腦下載」。
- （選用）vPro 機種進 BIOS／MEBx 確認 Intel AMT 未啟用（AMT 會繞過 Windows 防火牆直接在校園 IP 開管理埠）。

---

## 4. WSL2 使用條件（校園網路）

`%USERPROFILE%\.wslconfig`：

```ini
[wsl2]
networkingMode=nat
dnsTunneling=true
firewall=true
autoProxy=true
localhostForwarding=true
```

- **維持 NAT 模式**：區網連不到 WSL 內服務；禁止 `mirrored`／`bridged`（會讓 WSL 服務直接出現在校園網卡上）。
- **DNS 交給 Windows**：維持 `dnsTunneling=true` 與 WSL 自動產生之 `resolv.conf`（`nameserver 10.255.255.254`），禁止改成 `8.8.8.8`。
- **不在 WSL 架服務對外**：不裝 `dnsmasq`／`isc-dhcp-server`／`bind9`／`unbound`；`openssh-server` 須人工確認；`netsh interface portproxy` 只能綁 `127.0.0.1` 或 Tailscale IP，禁止 `0.0.0.0`。
- **Hyper-V 防火牆維持預設**：禁止 `Set-NetFirewallHyperVVMSetting -DefaultInboundAction Allow` 或停用。
- **不用在 WSL 內另裝 Tailscale**：WSL（NAT）經 Windows 主機路由即可連 Tailnet。
- **`SharedAccess` 相依**：微軟官方文件未提及；社群回報 WSL2 NAT 需要 ICS 服務，故設為「手動」由系統按需觸發，不得「自動」或在實體網卡啟用共用。
- **驗證**：`wsl -- cat /etc/resolv.conf`、`wsl -- getent hosts www.stust.edu.tw`、`wsl -- ping -c 4 <Tailscale IP>`、`wsl -- ss -tlnp`（不應有 `0.0.0.0:22` 的 sshd）。

---

## 5. AI Agent 多層門禁對照（五層工程 Harness）

| 層級 | 對應檔案 | 強制力 | 攔截範圍 |
| :--- | :--- | :--- | :--- |
| **常駐全域規則** | 五處全域規則檔（`GEMINI.md` / `CLAUDE.md` / `AGENTS.md`）與 `.claude/rules/campus-network-guard.md` | 引導層 | 校規依據、紅線、Ping 方式、WSL 使用條件 |
| **AntiGravity 硬門禁** | `~/.gemini/config/hooks.json` ＋ `hooks/pre_tool_guard.py --network-only`（及專案 `.agents/hooks/pre_tool_guard.py`；規則在旁邊的 `toolguard/`，複製時兩個一起） | 程式化 `deny` / `force_ask` | 見下方清單 |
| **Claude Code 硬門禁** | `~/.claude/settings.json`（`deny → ask`）＋ PreToolUse Hook `~/.claude/hooks/pre_tool_guard.py --network-only --claude` | `deny` / `ask` | 與 AntiGravity 同一支腳本（另檢查寫入 `.wslconfig`／`wsl.conf`／`resolv.conf` 的內容） |
| **自動化回歸測試** | `tests/test_harness_verification.py` | Exit Code `0` | 危險指令必被攔、合規指令不誤擋、Claude Code 轉接格式正確 |

- **硬封鎖（`deny`）**：Exit Node（當或用）、`--advertise-routes=<非空>`、Funnel、關閉防火牆／預設允許入站、啟動或自動啟動 `SharedAccess`/`DHCPServer`/`DNS`、啟用 ICS 共用或 IP 轉送、封鎖 UDP 68、未綁 Tailscale 的入站允許規則（含 `netsh ... dir=in action=allow`）、設定外部 DNS（含寫入 `resolv.conf`）、WSL `mirrored`／`bridged`／`firewall=false`、放寬 Hyper-V 防火牆、`portproxy` 綁 `0.0.0.0`、安裝或啟動 DNS／DHCP 伺服器、掃描工具（`nmap`/`masscan`/`hping`/`arp-scan`/`rustscan`/`nc -z`/`fping -g`）、P2P 下載軟體、`ping -t`/`-f`/大封包/高次數/迴圈掃描。
- **強制人工確認（`force_ask`）**：`ssh`/`scp`/`sftp`/`sshd`/`--ssh`、安裝 `openssh-server`、防火牆與網卡設定變更、`SharedAccess` 設手動、DNS 重設或改回學校 DNS、`portproxy` 綁本機或 Tailscale IP、`dnsTunneling=false`／`generateResolvConf=false`、`wsl --unregister`、對非 Tailnet 目標的 `ping`/`Test-Connection`/`Test-NetConnection`。
- **降低誤擋**：`git commit`／`git log`／`git grep`／`grep`／`rg`／`findstr`／`Select-String` 的參數視為資料不比對（含 `$(`、反引號、程序替換、`rg --pre` 時照常比對）。
- **學校 DNS 白名單**：預設 `120.117.2.1`、`120.117.2.2`（南臺），可用環境變數 `CAMPUS_DNS_SERVERS`（逗號分隔）覆寫。
